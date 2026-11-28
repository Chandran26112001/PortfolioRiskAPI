"""Load a small demo portfolio for the valuation endpoints.

Run with: uv run python -m scripts.seed_demo
Safe to run more than once: rows that already exist are left alone.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Fund, Position, Price, Security

AS_OF = date(2026, 11, 27)
FUND_CODE = "GLOBAL-EQ"

# symbol, name, sector, quantity, closing price on AS_OF.
# PG has no price on purpose, so the data-quality check has something to report.
HOLDINGS: list[tuple[str, str, str, str, str | None]] = [
    ("AAPL", "Apple Inc.", "Information Technology", "1200", "232.50"),
    ("MSFT", "Microsoft Corp.", "Information Technology", "600", "418.20"),
    ("NVDA", "NVIDIA Corp.", "Information Technology", "2000", "141.30"),
    ("JPM", "JPMorgan Chase & Co.", "Financials", "900", "238.75"),
    ("XOM", "Exxon Mobil Corp.", "Energy", "1500", "117.40"),
    ("JNJ", "Johnson & Johnson", "Health Care", "-300", "154.10"),
    ("AMZN", "Amazon.com Inc.", "Consumer Discretionary", "1100", "206.80"),
    ("PG", "Procter & Gamble Co.", "Consumer Staples", "1000", None),
]


def get_or_create_fund(session: Session) -> Fund:
    fund = session.scalar(select(Fund).where(Fund.code == FUND_CODE))
    if fund is None:
        fund = Fund(code=FUND_CODE, name="Global Equity Fund", base_currency="USD")
        session.add(fund)
    return fund


def get_or_create_security(session: Session, symbol: str, name: str, sector: str) -> Security:
    security = session.scalar(select(Security).where(Security.symbol == symbol))
    if security is None:
        security = Security(symbol=symbol, name=name, sector=sector, currency="USD")
        session.add(security)
    return security


def add_position_if_missing(
    session: Session, fund: Fund, security: Security, quantity: Decimal
) -> bool:
    session.flush()  # make sure fund.id and security.id are assigned
    exists = session.scalar(
        select(Position.id).where(
            Position.fund_id == fund.id,
            Position.security_id == security.id,
            Position.as_of_date == AS_OF,
        )
    )
    if exists is not None:
        return False
    session.add(Position(fund=fund, security=security, quantity=quantity, as_of_date=AS_OF))
    return True


def add_price_if_missing(session: Session, security: Security, close: Decimal) -> bool:
    session.flush()
    exists = session.scalar(
        select(Price.id).where(Price.security_id == security.id, Price.price_date == AS_OF)
    )
    if exists is not None:
        return False
    session.add(Price(security=security, price_date=AS_OF, close=close))
    return True


def seed(session: Session) -> tuple[int, int]:
    """Insert the demo rows. Returns (positions added, prices added)."""
    fund = get_or_create_fund(session)
    positions_added = prices_added = 0
    for symbol, name, sector, quantity, close in HOLDINGS:
        security = get_or_create_security(session, symbol, name, sector)
        positions_added += add_position_if_missing(session, fund, security, Decimal(quantity))
        if close is not None:
            prices_added += add_price_if_missing(session, security, Decimal(close))
    return positions_added, prices_added


def main() -> None:
    with SessionLocal.begin() as session:
        positions_added, prices_added = seed(session)
    print(f"{FUND_CODE} on {AS_OF}: {positions_added} positions and {prices_added} prices added")


if __name__ == "__main__":
    main()
