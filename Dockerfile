# syntax=docker/dockerfile:1

# Multi-stage build: stage 1 has uv and builds the virtual environment; stage 2 copies only
# the result, so the final image has no build tools and is smaller and safer.
# Base images are pinned to exact versions, so a rebuild next month gives the same image.

# ---- Stage 1: build ----------------------------------------------------------------------
FROM python:3.12.16-slim-trixie AS builder

COPY --from=ghcr.io/astral-sh/uv:0.9.17 /uv /bin/uv

# Compile .py to .pyc at build time (faster start); copy files instead of hard-linking
# from the cache mount; use the image's Python, never download one.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies before code: this layer is reused until pyproject.toml or uv.lock change,
# so a code-only change rebuilds in seconds. --frozen fails if uv.lock is out of date.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY scripts ./scripts

# ---- Stage 2: runtime --------------------------------------------------------------------
FROM python:3.12.16-slim-trixie AS runtime

# Never run as root: if the app is compromised, the attacker isn't root in the container.
RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app
COPY --from=builder --chown=app:app /app /app

# The venv's bin first on PATH, so `uvicorn` and `alembic` are the venv's.
# PYTHONUNBUFFERED: logs reach `docker logs` immediately instead of sitting in a buffer.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER app
EXPOSE 8000

# Liveness only. The slim image has no curl, so use Python's own HTTP client.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Exec form (a JSON list): uvicorn is PID 1 and receives SIGTERM from `docker stop`,
# so it finishes in-flight requests before exiting. Shell form would swallow the signal.
# Worker processes come from $WEB_CONCURRENCY, which uvicorn reads for --workers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
