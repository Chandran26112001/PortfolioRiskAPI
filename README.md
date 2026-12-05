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

## Run everything in Docker

```powershell
docker compose up -d --build   # Oracle, then the migration job, then the API
docker compose ps              # risk-api should show (healthy)
docker compose logs -f api     # follow the API logs
docker compose down            # stop (data stays in the oracle-data volume)
```

The API listens on http://127.0.0.1:8000 (stop any local `uvicorn` first, it uses the same
port). `/health` is liveness, `/ready` also checks Oracle. The API container is limited to
2 CPUs and 1 GB, and runs `WEB_CONCURRENCY` (default 2) uvicorn worker processes.

## Run everything on Kubernetes (Docker Desktop)

Oracle and the API both run in the cluster; docker compose is not needed. Docker is only
used to build the image. Stop the compose stack first (`docker compose stop`) so port 1521
is free.

```powershell
kubectl config use-context docker-desktop
docker build -t portfolio-risk-api:dev .
kubectl apply -f k8s/namespace.yaml
$pw = (Select-String -Path .env -Pattern '^ORACLE_APP_PASSWORD=(.*)$').Matches[0].Groups[1].Value; kubectl -n risk create secret generic risk-api-db --from-literal=ORACLE_APP_PASSWORD=$pw
$pw = (Select-String -Path .env -Pattern '^ORACLE_PASSWORD=(.*)$').Matches[0].Groups[1].Value; kubectl -n risk create secret generic oracle-admin --from-literal=ORACLE_PASSWORD=$pw
kubectl apply -f k8s/configmap.yaml -f k8s/oracle-db.yaml
kubectl -n risk rollout status statefulset/oracle --timeout=420s   # first start copies 3 GB
kubectl apply -f k8s/migrate-job.yaml
kubectl -n risk wait --for=condition=complete job/risk-migrate --timeout=180s
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl -n risk rollout status deployment/risk-api
kubectl -n risk exec deploy/risk-api -- python -m scripts.seed_demo   # optional demo data
```

- API: http://localhost:8080. Oracle: `localhost:1521` (service `oracle-db-local`, for
  DBeaver and pytest; local development only).
- Oracle's data lives on a PersistentVolumeClaim (`oradata-oracle-0`), so it survives pod
  restarts. `kubectl delete namespace risk` removes everything, data included.
- The test schema: `$pw = (Select-String -Path .env -Pattern '^ORACLE_TEST_PASSWORD=(.*)$').Matches[0].Groups[1].Value; kubectl -n risk exec oracle-0 -- createAppUser risk_test $pw`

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
