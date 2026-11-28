"""Valuation queries: the aggregation runs inside Oracle, one query per endpoint."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Position, Price, Security

# A position is valued with its security's closing price on the position's date.
PRICE_ON_POSITION_DATE = and_(
    Price.security_id == Position.security_id, Price.price_date == Position.as_of_date
)


@dataclass(frozen=True)
class PositionValueRow:
    symbol: str
    sector: str
    quantity: Decimal
    close: Decimal | None  # None when there is no price for that date
    market_value: Decimal | None
    weight: Decimal | None  # None when the fund's total market value is zero


@dataclass(frozen=True)
class SectorValueRow:
    sector: str
    market_value: Decimal
    weight: Decimal | None


class ValuationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def position_values(self, fund_id: int, as_of_date: date) -> list[PositionValueRow]:
        """Every position with its market value and weight, in a single query.

        SUM(...) OVER () is an analytic function: the fund total on every row, without
        a second query. NULLIF avoids ORA-01476 (divide by zero) for a fund worth zero.
        """
        market_value = Position.quantity * Price.close
        fund_total = func.sum(market_value).over()
        query = (
            select(
                Security.symbol,
                Security.sector,
                Position.quantity,
                Price.close,
                market_value.label("market_value"),
                (market_value / func.nullif(fund_total, 0)).label("weight"),
            )
            .select_from(Position)
            .join(Security, Security.id == Position.security_id)
            .outerjoin(Price, PRICE_ON_POSITION_DATE)  # outer join keeps unpriced positions
            .where(Position.fund_id == fund_id, Position.as_of_date == as_of_date)
            .order_by(Security.symbol)
        )
        return [PositionValueRow(**row._mapping) for row in self._session.execute(query)]

    def sector_values(self, fund_id: int, as_of_date: date) -> list[SectorValueRow]:
        """Market value and weight per sector: GROUP BY in Oracle, priced positions only."""
        market_value = func.sum(Position.quantity * Price.close)
        query = (
            select(
                Security.sector,
                market_value.label("market_value"),
                (market_value / func.nullif(func.sum(market_value).over(), 0)).label("weight"),
            )
            .select_from(Position)
            .join(Security, Security.id == Position.security_id)
            .join(Price, PRICE_ON_POSITION_DATE)
            .where(Position.fund_id == fund_id, Position.as_of_date == as_of_date)
            .group_by(Security.sector)
            .order_by(market_value.desc())
        )
        return [SectorValueRow(**row._mapping) for row in self._session.execute(query)]
