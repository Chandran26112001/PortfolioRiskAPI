"""Unit tests for the valuation service: no database, no HTTP.

A fake repository returns hand-made rows, so edge cases that are awkward to set up in
Oracle (a fund worth exactly zero, rounding ties) are quick to test. Like a Mockito stub.
"""

from datetime import date
from decimal import Decimal

import pytest

from app.errors import NotFoundError
from app.models import Fund
from app.repositories.valuation import PositionValueRow, SectorValueRow
from app.schemas.valuation import FundValuation
from app.services.valuation import value_fund

AS_OF = date(2026, 11, 27)
FUND = Fund(id=1, code="TEST-FUND", name="Test Fund", base_currency="USD")


class FakeValuationRepository:
    """Stands in for ValuationRepository: same methods, canned results."""

    def __init__(self, rows: list[PositionValueRow]) -> None:
        self._rows = rows

    def position_values(self, fund_id: int, as_of_date: date) -> list[PositionValueRow]:
        return self._rows

    def sector_values(self, fund_id: int, as_of_date: date) -> list[SectorValueRow]:
        return []


def row(symbol: str, market_value: str, weight: str | None) -> PositionValueRow:
    return PositionValueRow(
        symbol=symbol,
        sector="Energy",
        quantity=Decimal(1),
        close=Decimal(market_value).copy_abs(),
        market_value=Decimal(market_value),
        weight=None if weight is None else Decimal(weight),
    )


def valuation_of(*rows: PositionValueRow) -> FundValuation:
    return value_fund(FakeValuationRepository(list(rows)), FUND, AS_OF)  # type: ignore[arg-type]


def test_money_uses_bankers_rounding() -> None:
    # Half-up would give 10.01; half-even rounds the tie to the even digit.
    result = valuation_of(row("A", "10.005", "1"))

    assert result.market_value == Decimal("10.00")


def test_long_and_short_cancelling_out_is_reported() -> None:
    result = valuation_of(row("LONG", "100", None), row("SHORT", "-100", None))

    assert result.market_value == Decimal("0.00")
    assert [issue.code for issue in result.issues] == ["zero_market_value"]


def test_weights_far_from_one_are_reported() -> None:
    result = valuation_of(row("A", "50", "0.5"), row("B", "40", "0.4"))

    assert [issue.code for issue in result.issues] == ["weights_do_not_sum_to_one"]


def test_tiny_rounding_drift_in_weights_is_tolerated() -> None:
    thirds = [row(symbol, "1", "0.3333333") for symbol in "ABC"]

    result = valuation_of(*thirds)

    assert result.issues == []


def test_fund_without_positions_is_not_found() -> None:
    with pytest.raises(NotFoundError):
        valuation_of()
