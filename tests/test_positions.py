"""API tests for /funds/{code}/positions."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

FUND = {"code": "TEST-FUND", "name": "Test Fund", "base_currency": "USD"}
SECURITY = {"symbol": "TEST1", "name": "Test Corp", "sector": "Energy", "currency": "USD"}
POSITION = {"symbol": "TEST1", "quantity": "1500", "as_of_date": "2026-11-27"}
URL = "/funds/TEST-FUND/positions"


@pytest.fixture(autouse=True)
def fund_and_security(client: TestClient) -> None:
    """Every test in this file starts with one fund and one security."""
    client.post("/funds", json=FUND)
    client.post("/securities", json=SECURITY)


def test_create_returns_201_and_the_position(client: TestClient) -> None:
    response = client.post(URL, json=POSITION)

    assert response.status_code == 201
    body = response.json()
    assert body["fund_code"] == "TEST-FUND"
    assert body["symbol"] == "TEST1"
    assert Decimal(body["quantity"]) == Decimal("1500")  # Decimal arrives as a JSON string
    assert body["as_of_date"] == "2026-11-27"


def test_short_position_is_allowed(client: TestClient) -> None:
    response = client.post(URL, json={**POSITION, "quantity": "-250.5"})

    assert response.status_code == 201
    assert Decimal(response.json()["quantity"]) == Decimal("-250.5")


@pytest.mark.parametrize("quantity", ["0", "1.1234567", "1e20", "abc"])
def test_invalid_quantity_returns_422(client: TestClient, quantity: str) -> None:
    response = client.post(URL, json={**POSITION, "quantity": quantity})

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["details"]] == ["body.quantity"]


def test_unknown_security_returns_404(client: TestClient) -> None:
    response = client.post(URL, json={**POSITION, "symbol": "NOPE"})

    assert response.status_code == 404


def test_unknown_fund_returns_404(client: TestClient) -> None:
    response = client.post("/funds/NOPE/positions", json=POSITION)

    assert response.status_code == 404


def test_same_security_twice_on_one_date_returns_409(client: TestClient) -> None:
    client.post(URL, json=POSITION)

    response = client.post(URL, json=POSITION)

    assert response.status_code == 409


def test_list_filters_by_date(client: TestClient) -> None:
    client.post(URL, json=POSITION)
    client.post(URL, json={**POSITION, "as_of_date": "2026-11-26"})

    response = client.get(URL, params={"as_of": "2026-11-26"})

    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["as_of_date"] == "2026-11-26"
