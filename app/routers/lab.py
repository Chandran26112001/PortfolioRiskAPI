"""Concurrency lab: the same work done six ways, to see where it runs and what it blocks.

Only mounted when LAB_ENABLED=true. Each response says which process and thread did the
work, and when, so a load test can draw a timeline.

  wait-async            async def + await asyncio.sleep   I/O wait, event loop stays free
  wait-blocking-async   async def + time.sleep            BUG: blocks the event loop
  wait-thread           def + time.sleep                  I/O wait, in the thread pool
  cpu-async             async def + CPU work              BUG: blocks the event loop
  cpu-thread            def + CPU work                    thread pool, but the GIL serialises it
  cpu-process           async def + process pool          real parallelism, loop stays free
"""

import asyncio
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.risk.var import demo_var
from app.schemas.lab import LabTiming

router = APIRouter(prefix="/lab", tags=["lab"])

WaitMs = Annotated[int, Query(ge=1, le=5000, description="How long to wait.")]
Days = Annotated[int, Query(ge=100, le=500_000, description="Simulated days of VaR.")]


def _timing(mode: str, work: Callable[[], float | None], server_pid: int) -> LabTiming:
    started_at = time.time()
    var = work()
    return LabTiming(
        mode=mode,
        server_pid=server_pid,
        work_pid=os.getpid(),
        thread=threading.current_thread().name,
        started_at=started_at,
        finished_at=time.time(),
        var=var,
    )


def _sleep(ms: int) -> None:
    time.sleep(ms / 1000)


def _var(days: int) -> float:
    return demo_var(days).var


def timed_var(days: int, server_pid: int) -> LabTiming:
    """Runs inside a pool process. Top-level, so the pool can pickle a reference to it."""
    return _timing("cpu-process", lambda: _var(days), server_pid)


@router.get("/wait-async")
async def wait_async(ms: WaitMs = 200) -> LabTiming:
    started_at = time.time()
    await asyncio.sleep(ms / 1000)  # hands control back to the event loop while waiting
    return LabTiming(
        mode="wait-async",
        server_pid=os.getpid(),
        work_pid=os.getpid(),
        thread=threading.current_thread().name,
        started_at=started_at,
        finished_at=time.time(),
    )


@router.get("/wait-blocking-async")
async def wait_blocking_async(ms: WaitMs = 200) -> LabTiming:
    return _timing("wait-blocking-async", lambda: _sleep(ms), os.getpid())


@router.get("/wait-thread")
def wait_thread(ms: WaitMs = 200) -> LabTiming:
    return _timing("wait-thread", lambda: _sleep(ms), os.getpid())


@router.get("/cpu-async")
async def cpu_async(days: Days = 60_000) -> LabTiming:
    return _timing("cpu-async", lambda: _var(days), os.getpid())


@router.get("/cpu-thread")
def cpu_thread(days: Days = 60_000) -> LabTiming:
    return _timing("cpu-thread", lambda: _var(days), os.getpid())


@router.get("/cpu-process")
async def cpu_process(request: Request, days: Days = 60_000) -> LabTiming:
    pool: ProcessPoolExecutor = request.app.state.cpu_pool
    loop = asyncio.get_running_loop()
    # The event loop awaits the result without blocking; if every pool process is busy,
    # the job queues in the pool, which also caps how much CPU work runs at once.
    return await loop.run_in_executor(pool, timed_var, days, os.getpid())
