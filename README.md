# Portfolio Risk API

A FastAPI service for fund valuation, sector exposure and historical VaR/Expected Shortfall.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Docker.

```powershell
uv sync
Copy-Item .env.example .env   # then set your own passwords in .env
docker compose up -d          # starts Oracle Free; wait until `docker compose ps` shows (healthy)
uv run alembic upgrade head   # creates the tables
uv run python -m scripts.seed_demo   # optional: demo fund GLOBAL-EQ on 2026-11-27
uv run uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs. Set `SQL_ECHO=true` in `.env` to log every SQL statement.

## Tests

Tests run against Oracle, in a separate schema (`risk_test`), so dev data is never touched.
Each test runs in a transaction that is rolled back; the schema is migrated automatically.

One-time setup, after setting `ORACLE_TEST_PASSWORD` in `.env`:

```powershell
$pw = (Select-String -Path .env -Pattern '^ORACLE_TEST_PASSWORD=(.*)$').Matches[0].Groups[1].Value; docker exec risk-oracle createAppUser risk_test $pw
```

Then:

```powershell
uv run pytest            # all tests
uv run pytest --cov      # with a coverage report
```

## Code quality

```powershell
uv run ruff check .
uv run ruff format .
```
