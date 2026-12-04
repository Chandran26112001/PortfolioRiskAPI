"""API tests for valuation and exposure, against the GLOBAL-EQ demo portfolio in Oracle.

Expected numbers were worked out by hand (quantity x close) in Stage 3.
"""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.models import Fund
from tests.conftest import QueryCounter

VALUATION = "/funds/GLOBAL-EQ/valuation"
EXPOSURE = "/funds/GLOBAL-EQ/exposure"
AS_OF = {"as_of": "2026-11-27"}


def test_valuation_values_each_priced_position(client: TestClient, demo_fund: Fund) -> None:
    body = client.get(VALUATION, params=AS_OF).json()

    assert body["market_value"] == "1384745.00"
    weights = {p["symbol"]: p["weight"] for p in body["positions"]}
    assert weights == {
        "AAPL": "0.201481",
        "AMZN": "0.164276",
        "JNJ": "-0.033385",  # short position: negative weight
        "JPM": "0.155173",
        "MSFT": "0.181203",
        "NVDA": "0.204081",
        "XOM": "0.127171",
    }


def test_valuation_weights_sum_to_one(client: TestClient, demo_fund: Fund) -> None:
    body = client.get(VALUATION, params=AS_OF).json()

    assert sum(Decimal(p["weight"]) for p in body["positions"]) == Decimal("1")


def test_unpriced_position_is_reported_not_hidden(client: TestClient, demo_fund: Fund) -> None:
    body = client.get(VALUATION, params=AS_OF).json()

    assert "PG" not in [p["symbol"] for p in body["positions"]]
    assert [issue["code"] for issue in body["issues"]] == ["missing_price"]
    assert "PG" in body["issues"][0]["message"]


def test_adding_the_missing_price_clears_the_issue(client: TestClient, demo_fund: Fund) -> None:
    client.post("/securities/PG/prices", json={"price_date": "2026-11-27", "close": "165.00"})

    body = client.get(VALUATION, params=AS_OF).json()

    assert body["market_value"] == "1549745.00"
    assert body["issues"] == []


def test_exposure_groups_by_sector_largest_first(client: TestClient, demo_fund: Fund) -> None:
    body = client.get(EXPOSURE, params=AS_OF).json()

    assert body["market_value"] == "1384745.00"
    assert [(s["sector"], s["market_value"]) for s in body["sectors"]] == [
        ("Information Technology", "812520.00"),
        ("Consumer Discretionary", "227480.00"),
        ("Financials", "214875.00"),
        ("Energy", "176100.00"),
        ("Health Care", "-46230.00"),
    ]


def test_date_without_positions_returns_404(client: TestClient, demo_fund: Fund) -> None:
    response = client.get(VALUATION, params={"as_of": "2020-01-01"})

    assert response.status_code == 404


def test_missing_date_returns_422(client: TestClient, demo_fund: Fund) -> None:
    response = client.get(VALUATION)

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["details"]] == ["query.as_of"]


def test_valuation_runs_a_fixed_number_of_queries(
    client: TestClient, demo_fund: Fund, query_counter: QueryCounter
) -> None:
    """Guards against N+1: one query for the fund, one for all positions, however many."""
    client.get(VALUATION, params=AS_OF)

    assert len(query_counter.selects) == 2
