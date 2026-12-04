"""API tests for /securities: happy path, normalisation, validation, 404 and 409."""

import pytest
from fastapi.testclient import TestClient

NEW_SECURITY = {"symbol": "TEST1", "name": "Test Corp", "sector": "Energy", "currency": "USD"}


def test_create_returns_201_and_the_security(client: TestClient) -> None:
    response = client.post("/securities", json=NEW_SECURITY)

    assert response.status_code == 201
    assert response.json() == NEW_SECURITY


def test_create_normalises_symbol_and_currency(client: TestClient) -> None:
    response = client.post(
        "/securities", json={**NEW_SECURITY, "symbol": " brk.b ", "currency": "usd"}
    )

    assert response.status_code == 201
    assert response.json()["symbol"] == "BRK.B"
    assert response.json()["currency"] == "USD"


def test_created_security_can_be_read_back(client: TestClient) -> None:
    client.post("/securities", json=NEW_SECURITY)

    response = client.get("/securities/test1")

    assert response.status_code == 200
    assert response.json() == NEW_SECURITY


def test_duplicate_symbol_returns_409(client: TestClient) -> None:
    client.post("/securities", json=NEW_SECURITY)

    response = client.post("/securities", json=NEW_SECURITY)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_unknown_symbol_returns_404(client: TestClient) -> None:
    response = client.get("/securities/NOPE")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Security NOPE not found",
        "details": [],
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sector", "Crypto"),
        ("currency", "US"),
        ("symbol", "WAY-TOO-LONG-SYMBOL"),
        ("name", "   "),
    ],
)
def test_invalid_field_returns_422_naming_the_field(
    client: TestClient, field: str, value: str
) -> None:
    response = client.post("/securities", json={**NEW_SECURITY, field: value})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert [detail["field"] for detail in body["details"]] == [f"body.{field}"]


def test_unknown_field_is_rejected(client: TestClient) -> None:
    response = client.post("/securities", json={**NEW_SECURITY, "isin": "US0378331005"})

    assert response.status_code == 422
    assert [detail["field"] for detail in response.json()["details"]] == ["body.isin"]


def test_list_is_paginated_and_ordered_by_symbol(client: TestClient) -> None:
    for symbol in ["PAGE3", "PAGE1", "PAGE2"]:
        client.post("/securities", json={**NEW_SECURITY, "symbol": symbol})

    response = client.get("/securities", params={"limit": 2, "offset": 1})

    body = response.json()
    assert [item["symbol"] for item in body["items"]] == ["PAGE2", "PAGE3"]
    assert (body["total"], body["limit"], body["offset"]) == (3, 2, 1)


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 501}, {"offset": -1}])
def test_out_of_range_paging_returns_422(client: TestClient, params: dict[str, int]) -> None:
    response = client.get("/securities", params=params)

    assert response.status_code == 422
