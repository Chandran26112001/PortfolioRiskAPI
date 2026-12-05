"""The lab endpoints report where they ran. Mounted on a small test app with a 1-process pool."""

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cpu import create_cpu_pool
from app.routers import lab


@pytest.fixture(scope="module")
def lab_client() -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(lab.router)
    app.state.cpu_pool = create_cpu_pool(1)
    with TestClient(app) as client:
        yield client
    app.state.cpu_pool.shutdown()


@pytest.mark.parametrize(
    ("path", "on_event_loop"),
    [
        ("/lab/wait-async?ms=5", True),
        ("/lab/wait-blocking-async?ms=5", True),
        ("/lab/wait-thread?ms=5", False),
        ("/lab/cpu-async?days=500", True),
        ("/lab/cpu-thread?days=500", False),
    ],
)
def test_async_def_runs_on_the_event_loop_and_def_in_a_thread(
    lab_client: TestClient, path: str, on_event_loop: bool
) -> None:
    body = lab_client.get(path).json()

    assert body["work_pid"] == body["server_pid"] == os.getpid()
    # `def` routes run in the thread pool, whose threads are named "AnyIO worker thread".
    in_thread_pool = body["thread"] == "AnyIO worker thread"
    assert in_thread_pool is not on_event_loop


def test_cpu_process_runs_in_another_process(lab_client: TestClient) -> None:
    body = lab_client.get("/lab/cpu-process?days=500").json()

    assert body["server_pid"] == os.getpid()
    assert body["work_pid"] != os.getpid()
    assert body["var"] > 0


def test_lab_is_not_mounted_by_default() -> None:
    from app.main import app

    assert not any(path.startswith("/lab") for path in app.openapi()["paths"])
