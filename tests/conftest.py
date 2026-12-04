"""Shared test fixtures: a migrated Oracle test schema, and one rolled-back transaction per test.

pytest finds this file automatically; every test can ask for these fixtures by name.

How isolation works:
1. Once per test run, Alembic migrates the test schema (risk_test), exactly as in production.
2. Each test opens one connection and starts a transaction on it.
3. Every request the test makes gets its own session inside that transaction (a SAVEPOINT),
   so the app behaves as in production: commit on success, roll back on error.
4. When the test ends, the outer transaction is rolled back. Nothing is ever kept.
"""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, Connection, Engine, create_engine, event, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.main import app
from app.models import Fund
from scripts.seed_demo import FUND_CODE, seed


class DatabaseSettingsForTests(BaseSettings):
    """Credentials of the test schema, read from .env or environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    oracle_test_user: str = "risk_test"
    oracle_test_password: SecretStr


def database_url_for_tests() -> URL:
    """Same host, port and service as the app; only the user and password differ."""
    settings = DatabaseSettingsForTests()
    return get_settings().database_url.set(
        username=settings.oracle_test_user,
        password=settings.oracle_test_password.get_secret_value(),
    )


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """One engine for the whole run, with the test schema migrated to the latest version."""
    engine = create_engine(database_url_for_tests())
    with engine.begin() as connection:
        alembic_config = Config("alembic.ini")
        alembic_config.attributes["connection"] = connection
        command.upgrade(alembic_config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """A connection with an open transaction that is always rolled back."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


def _session_on(connection: Connection) -> Session:
    # create_savepoint: the session's commit/rollback only affect a SAVEPOINT,
    # never the test's outer transaction.
    return Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


@pytest.fixture
def db_session(connection: Connection) -> Iterator[Session]:
    """For arranging data directly in the database, and checking it afterwards."""
    with _session_on(connection) as session:
        yield session


@pytest.fixture
def client(connection: Connection) -> Iterator[TestClient]:
    """An HTTP client for the app, with get_session swapped for the test transaction."""

    def session_for_request() -> Iterator[Session]:
        with _session_on(connection) as session, session.begin():
            yield session

    app.dependency_overrides[get_session] = session_for_request
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def demo_fund(db_session: Session) -> Fund:
    """The GLOBAL-EQ demo portfolio (8 positions, PG unpriced) from scripts/seed_demo.py."""
    seed(db_session)
    db_session.flush()
    return db_session.scalars(select(Fund).where(Fund.code == FUND_CODE)).one()


class QueryCounter:
    def __init__(self) -> None:
        self.statements: list[str] = []

    @property
    def selects(self) -> list[str]:
        """Only the queries; SAVEPOINT and INSERT statements are left out."""
        return [s for s in self.statements if s.lstrip().upper().startswith("SELECT")]


@pytest.fixture
def query_counter(engine: Engine) -> Iterator[QueryCounter]:
    """Counts the SQL statements sent to Oracle, to catch N+1 problems in tests."""
    counter = QueryCounter()

    def record(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        counter.statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    yield counter
    event.remove(engine, "before_cursor_execute", record)
