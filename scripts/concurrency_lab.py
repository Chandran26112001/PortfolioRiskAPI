"""Run the concurrency experiments against the API container and save the timings.

Run with: uv run python -m scripts.concurrency_lab
Needs Docker, with Oracle running. For each scenario it restarts the `api` container
(limited to 2 CPUs) with the given worker and pool sizes, fires concurrent requests at one
/lab endpoint, and meanwhile pings /health every 50 ms to see if the server stays responsive.
Results go to docs/concurrency-results.json.
"""

import asyncio
import json
import os
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx2

BASE_URL = "http://127.0.0.1:8000"
RESULTS = Path("docs/concurrency-results.json")
PROBE_INTERVAL = 0.05


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    path: str
    requests: int
    workers: int = 1
    pool_size: int = 0  # 0 = one per usable CPU


SCENARIOS = [
    Scenario("wait-async", "I/O wait, async def + await", "/lab/wait-async?ms=300", 20),
    Scenario(
        "wait-blocking-async",
        "I/O wait, async def + time.sleep (bug)",
        "/lab/wait-blocking-async?ms=300",
        8,
    ),
    Scenario("wait-thread", "I/O wait, def (thread pool)", "/lab/wait-thread?ms=300", 20),
    Scenario("cpu-async", "CPU, async def (bug)", "/lab/cpu-async", 8),
    Scenario("cpu-thread-1w", "CPU, def, 1 worker", "/lab/cpu-thread", 8),
    Scenario("cpu-thread-2w", "CPU, def, 2 workers", "/lab/cpu-thread", 8, workers=2),
    Scenario("cpu-process", "CPU, process pool of 2", "/lab/cpu-process", 8, pool_size=2),
    Scenario(
        "cpu-process-16",
        "CPU, process pool of 16 on 2 CPUs",
        "/lab/cpu-process",
        8,
        pool_size=16,
    ),
]


def restart_api(workers: int, pool_size: int) -> None:
    env = os.environ | {
        "LAB_ENABLED": "true",
        "WEB_CONCURRENCY": str(workers),
        "CPU_POOL_SIZE": str(pool_size),
    }
    subprocess.run(
        ["docker", "compose", "up", "-d", "--no-deps", "--force-recreate", "api"],
        env=env,
        check=True,
        capture_output=True,
    )


async def wait_until_ready(client: httpx2.AsyncClient) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if (await client.get("/ready")).status_code == 200:
                return
        except httpx2.TransportError:
            pass
        await asyncio.sleep(0.5)
    raise TimeoutError("API did not become ready")


async def probe_health(
    client: httpx2.AsyncClient, start: float, stop: asyncio.Event
) -> list[dict[str, float]]:
    """Ping /health every 50 ms; a slow answer means the event loop was blocked."""
    probes = []
    while not stop.is_set():
        sent = time.perf_counter()
        await client.get("/health")
        probes.append({"at": sent - start, "latency": time.perf_counter() - sent})
        await asyncio.sleep(PROBE_INTERVAL)
    return probes


async def timed_request(client: httpx2.AsyncClient, path: str, start: float) -> dict[str, Any]:
    sent = time.perf_counter()
    response = await client.get(path)
    response.raise_for_status()
    return response.json() | {"client_sent": sent - start, "latency": time.perf_counter() - sent}


async def run_scenario(scenario: Scenario) -> dict[str, Any]:
    restart_api(scenario.workers, scenario.pool_size)
    limits = httpx2.Limits(max_connections=100)
    async with httpx2.AsyncClient(base_url=BASE_URL, timeout=120, limits=limits) as client:
        await wait_until_ready(client)
        await asyncio.gather(*(client.get(scenario.path) for _ in range(4)))  # warm up

        stop = asyncio.Event()
        start = time.perf_counter()
        prober = asyncio.create_task(probe_health(client, start, stop))
        responses = await asyncio.gather(
            *(timed_request(client, scenario.path, start) for _ in range(scenario.requests))
        )
        wall = time.perf_counter() - start
        stop.set()
        probes = await prober

    print(
        f"{scenario.title:<40} wall {wall:5.2f}s   worst /health "
        f"{max(p['latency'] for p in probes) * 1000:6.0f} ms"
    )
    return asdict(scenario) | {"wall": wall, "responses": responses, "probes": probes}


async def main() -> None:
    results = [await run_scenario(scenario) for scenario in SCENARIOS]
    restart_api(workers=2, pool_size=0)  # back to the normal setup
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps({"cpu_limit": 2, "scenarios": results}, indent=1))
    print(f"Saved {RESULTS}")


if __name__ == "__main__":
    asyncio.run(main())
