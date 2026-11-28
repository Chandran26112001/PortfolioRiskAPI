"""Valuation rules: rounding for reporting, and data-quality checks.

Oracle does the arithmetic exactly (NUMBER is decimal). This layer only rounds the results
for display and flags data that would make the numbers misleading.
"""

from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from app.errors import NotFoundError
from app.models import Fund
from app.repositories.valuation import PositionValueRow, ValuationRepository
from app.schemas.valuation import (
    DataQualityIssue,
    FundExposure,
    FundValuation,
    PositionValue,
    SectorExposure,
)

MONEY = Decimal("0.01")
WEIGHT = Decimal("0.000001")
# Rounded weights can drift slightly from 1; more than this means a real problem.
WEIGHT_TOLERANCE = Decimal("0.0001")


def value_fund(repo: ValuationRepository, fund: Fund, as_of_date: date) -> FundValuation:
    rows = _position_rows(repo, fund, as_of_date)
    priced = [row for row in rows if row.market_value is not None]
    positions = [
        PositionValue(
            symbol=row.symbol,
            sector=row.sector,
            quantity=row.quantity,
            price=row.close,
            market_value=_round_money(row.market_value),
            weight=_round_weight(row.weight),
        )
        for row in priced
    ]
    return FundValuation(
        fund_code=fund.code,
        as_of_date=as_of_date,
        currency=fund.base_currency,
        market_value=_round_money(sum((row.market_value for row in priced), Decimal(0))),
        positions=positions,
        issues=_missing_price_issues(rows, as_of_date)
        + _weight_issues([p.weight for p in positions]),
    )


def sector_exposure(repo: ValuationRepository, fund: Fund, as_of_date: date) -> FundExposure:
    rows = _position_rows(repo, fund, as_of_date)
    sector_rows = repo.sector_values(fund.id, as_of_date)
    sectors = [
        SectorExposure(
            sector=row.sector,
            market_value=_round_money(row.market_value),
            weight=_round_weight(row.weight),
        )
        for row in sector_rows
    ]
    return FundExposure(
        fund_code=fund.code,
        as_of_date=as_of_date,
        currency=fund.base_currency,
        market_value=_round_money(sum((row.market_value for row in sector_rows), Decimal(0))),
        sectors=sectors,
        issues=_missing_price_issues(rows, as_of_date)
        + _weight_issues([s.weight for s in sectors]),
    )


def _position_rows(
    repo: ValuationRepository, fund: Fund, as_of_date: date
) -> list[PositionValueRow]:
    rows = repo.position_values(fund.id, as_of_date)
    if not rows:
        raise NotFoundError(f"Fund {fund.code} has no positions on {as_of_date}")
    return rows


def _missing_price_issues(
    rows: Iterable[PositionValueRow], as_of_date: date
) -> list[DataQualityIssue]:
    return [
        DataQualityIssue(
            code="missing_price",
            message=f"{row.symbol} has no price on {as_of_date}; excluded from the totals",
        )
        for row in rows
        if row.close is None
    ]


def _weight_issues(weights: list[Decimal | None]) -> list[DataQualityIssue]:
    if not weights:
        return []
    if any(weight is None for weight in weights):
        return [
            DataQualityIssue(
                code="zero_market_value",
                message="Total market value is zero, so weights can't be calculated",
            )
        ]
    total = sum(weights, Decimal(0))
    if abs(total - 1) > WEIGHT_TOLERANCE:
        return [
            DataQualityIssue(
                code="weights_do_not_sum_to_one",
                message=f"Weights sum to {total}, expected 1",
            )
        ]
    return []


def _round_money(value: Decimal) -> Decimal:
    # Banker's rounding (half to even) avoids a systematic upward bias across many rounds.
    return value.quantize(MONEY, rounding=ROUND_HALF_EVEN)


def _round_weight(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(WEIGHT, rounding=ROUND_HALF_EVEN)
