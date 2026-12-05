"""How many CPUs this process may really use, and a process pool sized to match.

os.cpu_count() reports the host's cores (16 on the dev machine), even inside a container
limited to 2. Sizing a pool from it would start 16 processes fighting over 2 cores.
The real limit is in the cgroup file /sys/fs/cgroup/cpu.max: "200000 100000" means
200 ms of CPU time per 100 ms, which is 2 CPUs. "max 100000" means no limit.
"""

import math
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

CGROUP_CPU_MAX = Path("/sys/fs/cgroup/cpu.max")


def cgroup_cpu_limit(cpu_max: Path = CGROUP_CPU_MAX) -> float | None:
    """The container's CPU limit in cores, or None if there is no limit (or no cgroup)."""
    try:
        quota, period = cpu_max.read_text().split()
    except (OSError, ValueError):
        return None
    if quota == "max":
        return None
    return int(quota) / int(period)


def usable_cpus(cpu_max: Path = CGROUP_CPU_MAX) -> int:
    """Cores this process may use: the smaller of the cores it may run on and the limit."""
    if hasattr(os, "sched_getaffinity"):  # Linux: the cores this process is pinned to
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count() or 1
    limit = cgroup_cpu_limit(cpu_max)
    if limit is None:
        return cores
    # A 1.5-CPU limit gives 1 process: a second would only be throttled half the time.
    return max(1, min(cores, math.floor(limit)))


def create_cpu_pool(size: int) -> ProcessPoolExecutor:
    """A pool of worker processes for CPU-bound jobs, started up front.

    "spawn" starts each worker as a fresh Python. The Linux default, "fork", copies the web
    server's memory, including its threads and open database connections, which can hang
    or corrupt them. Python 3.14 stops defaulting to fork for this reason.
    """
    pool = ProcessPoolExecutor(max_workers=size, mp_context=multiprocessing.get_context("spawn"))
    # Start the workers now, so the first requests don't pay the start-up time.
    for future in [pool.submit(os.getpid) for _ in range(size)]:
        future.result()
    return pool
