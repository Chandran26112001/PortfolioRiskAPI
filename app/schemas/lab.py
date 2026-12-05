"""Response model for the concurrency lab: who ran a request, and when."""

from pydantic import BaseModel


class LabTiming(BaseModel):
    mode: str
    server_pid: int  # the uvicorn worker process that received the request
    work_pid: int  # the process that did the work (a pool process for cpu-in-process)
    thread: str  # the thread that did the work in that process
    started_at: float  # Unix time, seconds; all processes in a container share one clock
    finished_at: float
    var: float | None = None
