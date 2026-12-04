"""Health checks, called by load balancers and container platforms.

/health (liveness): is the process alive? If not, the platform restarts the container.
/ready (readiness): can it serve requests right now? If not, the platform stops sending
traffic but does not restart it. A database outage should fail readiness, never liveness,
or every replica would be restarted in a loop while the database is down.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.dependencies import SessionDep
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
async def get_health() -> HealthResponse:
    """Report that the process is up. Deliberately checks nothing else."""
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    summary="Readiness check",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unreachable"}},
)
def get_ready(session: SessionDep) -> HealthResponse:
    """Report whether the database answers. `def`, because the query blocks."""
    try:
        session.execute(text("SELECT 1 FROM DUAL"))
    except DBAPIError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unavailable") from exc
    return HealthResponse(status="ok")
