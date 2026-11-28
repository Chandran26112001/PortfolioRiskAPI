"""Do the valuation in pandas and compare it with the SQL version.

Run with: uv run python -m scripts.sql_vs_pandas
Read-only: it only runs SELECT statements.
"""

from decimal import Decimal

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Fund, Position, Price, Security
from app.repositories.valuation import PRICE_ON_POSITION_DATE, ValuationRepository
from scripts.seed_demo import AS_OF, FUND_CODE


def load_positions(session: Session, fund_id: int) -> pd.DataFrame:
    """Raw rows only: no arithmetic in SQL, so all the work happens in pandas."""
    query = (
        select(Security.symbol, Security.sector, Position.quantity, Price.close)
        .select_from(Position)
        .join(Security, Security.id == Position.security_id)
        .outerjoin(Price, PRICE_ON_POSITION_DATE)
        .where(Position.fund_id == fund_id, Position.as_of_date == AS_OF)
    )
    # coerce_float=True is the default: Oracle's exact NUMBER values become float64.
    return pd.read_sql(query, session.connection())


def value_positions(frame: pd.DataFrame) -> pd.DataFrame:
    priced = frame.dropna(subset=["close"]).copy()
    priced["market_value"] = priced["quantity"] * priced["close"]
    priced["weight"] = priced["market_value"] / priced["market_value"].sum()
    return priced.sort_values("symbol")


def sector_totals(positions: pd.DataFrame) -> pd.Series:
    return positions.groupby("sector")["market_value"].sum().sort_values(ascending=False)


def main() -> None:
    with SessionLocal() as session:
        fund_id = session.scalars(select(Fund.id).where(Fund.code == FUND_CODE)).one()
        frame = load_positions(session, fund_id)
        sql_rows = ValuationRepository(session).position_values(fund_id, AS_OF)

    print("Column types pandas chose:")
    print(frame.dtypes.to_string(), end="\n\n")

    positions = value_positions(frame)
    print(positions.to_string(index=False), end="\n\n")
    print(sector_totals(positions).to_string(), end="\n\n")

    sql_total = sum((r.market_value for r in sql_rows if r.market_value is not None), Decimal(0))
    sql_aapl = next(r.weight for r in sql_rows if r.symbol == "AAPL")
    pandas_aapl = positions.loc[positions["symbol"] == "AAPL", "weight"].item()
    print(f"Total        SQL: {sql_total!r}")
    print(f"             pandas: {positions['market_value'].sum()!r}")
    print(f"AAPL weight  SQL: {sql_aapl!r}")
    print(f"             pandas: {pandas_aapl!r}")


if __name__ == "__main__":
    main()
