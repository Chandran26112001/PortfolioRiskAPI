"""Application entry point: creates the FastAPI app and registers the routers."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.cpu import create_cpu_pool, usable_cpus
from app.error_handlers import register_error_handlers
from app.routers import funds, health, lab, positions, prices, securities, valuation

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once per worker process: set-up before the first request, clean-up at shutdown.

    The Spring equivalent is @PostConstruct / @PreDestroy on a bean.
    """
    settings = get_settings()
    if settings.lab_enabled:
        size = settings.cpu_pool_size or usable_cpus()
        app.state.cpu_pool = create_cpu_pool(size)
        logger.info("CPU pool started: %d processes (usable CPUs: %d)", size, usable_cpus())
    yield
    if settings.lab_enabled:
        app.state.cpu_pool.shutdown()


app = FastAPI(
    title="Portfolio Risk API",
    description="Fund valuation, sector exposure and historical VaR/Expected Shortfall.",
    lifespan=lifespan,
)

register_error_handlers(app)

app.include_router(health.router)
app.include_router(securities.router)
app.include_router(prices.router)
app.include_router(funds.router)
app.include_router(positions.router)
app.include_router(valuation.router)
if get_settings().lab_enabled:
    app.include_router(lab.router)
