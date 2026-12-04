"""API tests for /funds and /securities/{symbol}/prices."""

import pytest
from fastapi.testclient import TestClient

FUND = {"code": "TEST-FUND", "name": "Test Fund", "base_currency": "USD"}
SECURITY = {"symbol": "TEST1", "name": "Test Corp", "sector": "Energy", "currency": "USD"}
PRICES = "/securities/TEST1/prices"


def test_fund_can_be_created_listed_and_read(client: TestClient) -> None:
    assert client.post("/funds", json=FUND).status_code == 201

    listed = client.get("/funds").json()
    fetched = client.get("/funds/test-fund").json()

    assert listed["items"] == [FUND]
    assert fetched == FUND


def test_duplicate_fund_code_returns_409(client: TestClient) -> None:
    client.post("/funds", json=FUND)

    assert client.post("/funds", json=FUND).status_code == 409


@pytest.fixture
def security(client: TestClient) -> None:
    client.post("/securities", json=SECURITY)


@pytest.mark.usefixtures("security")
def test_prices_are_listed_oldest_first(client: TestClient) -> None:
    for day, close in [("2026-11-27", "101.5"), ("2026-11-26", "100.25")]:
        client.post(PRICES, json={"price_date": day, "close": close})

    body = client.get(PRICES).json()

    assert [p["price_date"] for p in body["items"]] == ["2026-11-26", "2026-11-27"]
    assert body["total"] == 2


@pytest.mark.usefixtures("security")
@pytest.mark.parametrize("close", ["0", "-1"])
def test_price_must_be_positive(client: TestClient, close: str) -> None:
    response = client.post(PRICES, json={"price_date": "2026-11-27", "close": close})

    assert response.status_code == 422


@pytest.mark.usefixtures("security")
def test_second_price_for_the_same_day_returns_409(client: TestClient) -> None:
    price = {"price_date": "2026-11-27", "close": "101.5"}
    client.post(PRICES, json=price)

    assert client.post(PRICES, json=price).status_code == 409


def test_prices_of_unknown_security_return_404(client: TestClient) -> None:
    assert client.get("/securities/NOPE/prices").status_code == 404
