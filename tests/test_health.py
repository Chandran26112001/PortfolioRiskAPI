from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import get_session
from app.main import app


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_ok_when_the_database_answers(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_503_when_the_database_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    # Nothing listens on port 1, so connecting fails straight away.
    unreachable = create_engine("oracle+oracledb://nobody:nothing@127.0.0.1:1/?service_name=x")

    def session_without_database() -> Iterator[Session]:
        with Session(unreachable) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, session_without_database)
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"
