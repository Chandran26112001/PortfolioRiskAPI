"""Every error, whatever raised it, comes back in the same JSON shape."""

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_fund_repository
from app.main import app
from app.repositories.fund import FundRepository


def test_unknown_path_returns_404_in_our_shape(client: TestClient) -> None:
    response = client.get("/no-such-path")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Not Found", "details": []}


def test_wrong_method_returns_405_with_allow_header(client: TestClient) -> None:
    response = client.delete("/health")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"


def test_unexpected_error_returns_500_without_internals(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_repository() -> FundRepository:
        raise RuntimeError("ORA-12541: cannot connect to db-prod-07 as risk_app")

    # monkeypatch undoes the override after the test, even if it fails.
    monkeypatch.setitem(app.dependency_overrides, get_fund_repository, broken_repository)
    # By default TestClient re-raises server errors; here we want to see the 500 response.
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/funds")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_error",
        "message": "An unexpected error occurred",
        "details": [],
    }
    assert "db-prod-07" not in response.text
