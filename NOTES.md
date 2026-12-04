# Learning log

## Stage 0: Setup (completed 2026-11-15)

- **uv** is Maven plus SDKMAN in one tool. `pyproject.toml` is the `pom.xml`, `uv.lock` pins every package exactly (commit both), and `.venv` is this project's private package folder. Add packages with `uv add`, never `pip install`, and use `uv run` to run commands inside `.venv`.
- **Dev dependencies** (`uv add --dev`) are like Maven's `test` scope: ruff is only needed during development.
- **ruff** does both linting (`ruff check`) and formatting (`ruff format`). It exits with code 1 on problems, which is what will fail CI. `ANN` enforces type hints exist; it doesn't check they're correct.
- **Layout:** code lives in the `app/` package, and `__init__.py` marks a folder as a package. Folders get added when a stage needs them, not up front.
- **Routers** are `@RestController` classes and `@router.get` is `@GetMapping`, but routers are registered explicitly with `include_router`, not found by component scanning.
- **The return type annotation** (`-> HealthResponse`) drives response validation, filtering and the OpenAPI docs, so the docs can't drift from the code.
- **`async def` vs `def`:** `async def` runs on the single-threaded event loop, so it must never block. `def` runs in a thread pool. Blocking calls inside `async def` stall every request.
- **Liveness vs readiness:** `/health` only says the process is up. The database check belongs in a separate readiness probe (Stage 6).
- **ASGI** is Python's Servlet API: one `async def app(scope, receive, send)` contract. Uvicorn is the Tomcat, Starlette the `DispatcherServlet`, FastAPI the Spring MVC layer on top.
- **Scaling:** because of the GIL, one Python process effectively uses one CPU core for Python code. More cores means more processes (`--workers` or more containers).
- **PowerShell tip:** use `curl.exe`, because plain `curl` is an alias for `Invoke-WebRequest`.

## Stage 1: Domain models and API without a database (completed 2026-11-20)

- **Decimal vs float:** float is Java's `double` and can't hold 0.1 exactly. `Decimal` is `BigDecimal`. Always build it from a string: `Decimal("0.1")`, never `Decimal(0.1)`. Money stays `Decimal`; only the VaR maths (Stage 10) uses floats.
- **Pydantic models** are DTOs and Bean Validation in one step. If the object exists, it's valid. All errors are reported at once.
- **Reusable types** (`Symbol = Annotated[str, ...]`) are like a custom `@Symbol` constraint: one rule, used everywhere.
- **`BeforeValidator`** runs on raw input before the checks. I needed it because `pattern` checks the raw value, not the stripped/uppercased one. Lesson: test validation order, don't assume.
- **Create vs Read models:** Create forbids unknown fields (catches client typos), Read doesn't. Decimals go out as JSON strings so clients don't lose precision.
- **`Depends`** is `@Autowired`: a route declares `store: StoreDep` and FastAPI passes it in. Tests will swap it with `dependency_overrides` (like `@MockBean`).
- **`async def` + shared state:** no race in check-then-insert because there's no `await` in between and it all runs on one thread. With `def` routes (thread pool) I'd need a lock.
- **Errors:** the store raises `NotFoundError`/`ConflictError` (no HTTP knowledge); `error_handlers.py` maps them to 404/409 with one JSON shape. That's `@ControllerAdvice`. Also covers 422, unknown paths, 405 and crashes (500 hides internals).
- **In-memory data** is lost on every reload and isn't shared between worker processes: the database fixes this in Stage 2.

## Stage 2: Database on Oracle (completed 2026-11-28)

- **Oracle in Docker:** `compose.yaml` runs Oracle Free; passwords live in `.env` (git-ignored). The named volume `oracle-data` keeps data when the container is restarted or recreated; only `docker compose down -v` wipes it. Compose names the project after the folder (`fastapiproject`).
- **Settings:** `pydantic-settings` is `@ConfigurationProperties`; env vars win over `.env`. `SecretStr` hides the password in logs.
- **Engine** = `DataSource` + HikariCP pool. python-oracledb **thin mode** = JDBC thin driver (no Oracle Client install).
- **Models** (`app/models.py`) are JPA entities. Numeric `id` inside, symbol/code in the API. The DB enforces PK, FK, unique and check constraints too. Indexed the `security_id` FK (unindexed FKs cause table locks in Oracle). Column order in the unique key also serves "fund X on date D".
- **Alembic** = Flyway. `revision --autogenerate` drafts a migration from the models (always read it); `upgrade head` applies it; `upgrade head --sql` prints the script for a DBA.
- **Session per request** (`get_session` with `yield`) = `@Transactional`: commit on success, rollback on error. Repositories share the request's session.
- **Routes are `def` now**, because DB calls block; FastAPI runs them in the thread pool.
- **Duplicates:** Oracle raises ORA-00001, `flush_or_conflict` turns it into a 409. The DB is now the guard against races.
- **Pagination:** `?limit&offset` → `OFFSET n ROWS FETCH FIRST m ROWS ONLY` plus a `COUNT(*)`. Always order by something unique.
- **Bind variables:** `WHERE symbol = :symbol_1` = `PreparedStatement ?`. One parse, plan reuse, no SQL injection. `SQL_ECHO=true` shows them.

## Stage 3: Valuation endpoints (completed 2026-11-28)

- **Demo data:** `scripts/seed_demo.py` is idempotent (check, then insert), so running it twice adds nothing. Same idea as the Stage 9 batch load.
- **Oracle does the maths:** one query per endpoint. `SUM(...) OVER ()` is an analytic function that puts the fund total on every row, so the weight comes out of the same query. `NULLIF(total, 0)` avoids ORA-01476 (divide by zero). Exposure is a `GROUP BY sector`.
- **LEFT JOIN to prices** keeps positions without a price, so they can be reported instead of silently disappearing.
- **Service layer** (`app/services/valuation.py`) = `@Service`: routes → service → repository. It rounds (money 0.01, weights 6 dp, banker's rounding `ROUND_HALF_EVEN`) and runs the data-quality checks (`missing_price`, `zero_market_value`, `weights_do_not_sum_to_one`). Round once, at the end.
- **N+1:** 1 query for the list + 1 per item. Lazy loading in a loop gave 17 queries for 8 positions; `selectinload` + one `IN (...)` query gave 3; a single join gave 1. Same as Hibernate `LAZY` vs `@BatchSize` vs `JOIN FETCH`. Count queries with an engine event listener (`before_cursor_execute`).
- **SQL vs pandas:** `pd.read_sql` turns `NUMBER` into `float64` (17 digits instead of ~40). SQL for reported numbers and big tables (exact, moves less data); pandas for exploring and statistics like VaR.
- **Execution plan:** `EXPLAIN PLAN FOR ...` then `DBMS_XPLAN.DISPLAY`; read from the most indented line out. On 8 rows Oracle chose full scans and hash joins, which is right for tiny tables. With bind variables it can't see the values and picked the indexes instead. `EXPLAIN PLAN` is an estimate; `DBMS_XPLAN.DISPLAY_CURSOR` shows the plan actually used. `access(...)` = index lookup, `filter(...)` = read then check.

## Stage 4: Testing (completed 2026-11-28)

- **pytest** = JUnit. A test is any `test_*` function; `assert` is the whole assertion library. `@pytest.mark.parametrize` = `@ParameterizedTest`.
- **Fixtures** (`tests/conftest.py`) = `@BeforeEach` + Spring test beans in one idea: a test asks for `client` or `db_session` by parameter name and pytest builds it. `scope="session"` = built once per run (the migrated engine); `yield` = the teardown point.
- **Real Oracle, separate schema** `risk_test`: dev data is never touched. Not SQLite, because of Oracle-only behaviour: `''` is stored as NULL (ORA-01400), `REGEXP_LIKE` checks, analytic `SUM() OVER ()`, `OFFSET/FETCH`.
- **Alembic migrates the test schema** at the start of the run, so tests also catch a migration that doesn't match the models.
- **Isolation:** one outer transaction per test, rolled back at the end = `@Transactional` on a Spring test. Each request gets its own session on a SAVEPOINT, so commit/rollback behave as in production. Checked: the test tables are empty after a full run.
- **`dependency_overrides`** = `@MockBean`: swap `get_session` for the test transaction, or a repository for one that raises, to test the 500 path.
- **Test layers:** API tests through `TestClient` (most of them), service unit tests with a fake repository and no database (edge cases like a fund worth zero, banker's rounding ties), and Oracle tests that bypass Pydantic to prove the constraints hold.
- **N+1 guard:** a test counts the SELECTs a valuation request sends (2) and fails if that grows.
- **Warnings are errors** (`filterwarnings = ["error"]`): deprecations are fixed now, not found in production. `httpx2` replaced `httpx` for `TestClient`.
- **Coverage** 98% (`uv run pytest --cov`). Read the Missing column, not the percentage: the gaps here are the real `get_session` (replaced on purpose) and defensive branches.

## Stage 6: Containerise (completed 2026-12-04)

- **Multi-stage Dockerfile:** stage 1 has uv and builds `.venv`; stage 2 copies only `/app`, so no build tools ship. Like a Maven build stage + a JRE-only runtime image.
- **Layer caching:** copy `pyproject.toml` + `uv.lock` and `uv sync` *before* copying code, so a code change doesn't reinstall dependencies. `--frozen` fails the build if the lock file is stale.
- **Pinned images** (`python:3.12.16-slim-trixie`, `uv:0.9.17`): the same Dockerfile builds the same image next month.
- **Non-root user** `app` (uid 999). **`.dockerignore`** keeps `.env`, `.git`, `.venv` and tests out of the image.
- **Exec-form `CMD`**: uvicorn is PID 1, so `docker stop` (SIGTERM) reaches it and in-flight requests finish.
- **Config only through env vars:** no `.env` inside the image; compose passes `ORACLE_HOST=oracle` (the service name is the hostname) and the passwords. pydantic-settings reads them.
- **Migrations are a separate one-shot job** (`migrate` service), started after Oracle is healthy; the API starts only after it exits successfully. Never migrate at app start-up: replicas would race.
- **Liveness vs readiness:** `/health` checks nothing (restart if it fails); `/ready` runs `SELECT 1 FROM DUAL` and returns 503 if Oracle is down (stop sending traffic, don't restart).
- **Workers:** `WEB_CONCURRENCY=2` → uvicorn starts a parent process (PID 1) and 2 worker processes. Container limited to `cpus: 2`, `mem_limit: 1g`.
- **Trap:** inside the container `os.cpu_count()` says 16 (the host), but the cgroup limit (`/sys/fs/cgroup/cpu.max` = `200000 100000`) allows 2. Size workers and pools from the limit. Picked up in the concurrency part.
- **Image size 515 MB:** mostly pandas + numpy (~150 MB), needed for the risk engine.

## Stage 7: Kubernetes on Docker Desktop (completed 2026-12-04)

- **Order:** Dockerfile builds the image; `deployment.yaml` only says *run this image, N copies, with these limits and probes*. Docker Desktop's cluster uses the same Docker engine, so it sees `portfolio-risk-api:dev` without a registry (`imagePullPolicy: IfNotPresent`).
- **Objects** (`k8s/`): Namespace `risk` (delete it to remove everything) · ConfigMap = `application.yml` · Secret = the password, created from `.env` with `kubectl create secret` so it never goes into git · ExternalName Service `oracle-db` = a stable in-cluster name for the external database · Job = migrations once, waited on before deploying · Deployment · LoadBalancer Service on `localhost:8080`.
- **Resources:** `requests` (250m CPU, 256Mi) is what the scheduler reserves to place a pod; `limits` (1 CPU, 1Gi) is the cap. Over the CPU limit → throttled (slow); over the memory limit → OOMKilled and restarted.
- **One uvicorn process per pod** (`WEB_CONCURRENCY=1`), scaled with `replicas: 2`. Kubernetes then does the balancing, restarts and spreading across nodes that `--workers` would do inside one container.
- **Three probes:** startup (allow time to boot), liveness `/health` (restart if hung), readiness `/ready` (out of the load balancer if Oracle is down). Tested: stopping Oracle made pods `0/1` with 0 restarts.
- **Rolling update** `maxSurge: 1, maxUnavailable: 0`: a new pod must be Ready before an old one stops, so capacity never drops.
- **Security:** `runAsNonRoot` with a numeric `runAsUser: 999` (Kubernetes can't verify a user *name* isn't root).
- **Tried:** deleting a pod (replaced at once), scaling to 3, logs from all pods with `kubectl logs -l app=risk-api --prefix`.
- **Not done:** Kustomize overlays per environment (dev/prod values), HorizontalPodAutoscaler (needs metrics-server).

## Parked for later stages

- GIL in depth: CPU-bound vs I/O-bound work, and its effect on the web server (Stage 10).
- How many Uvicorn workers to run against CPU cores and memory, and checking with a load test (Stage 6), then replicas vs workers in Kubernetes (Stage 7).
- Deploying the app (Stage 13).
