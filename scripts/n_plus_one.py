"""Show the N+1 query problem, and two ways to avoid it.

Run with: uv run python -m scripts.n_plus_one
Read-only: it only runs SELECT statements.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal

from sqlalchemy import Select, event, select
from sqlalchemy.orm import Session, selectinload

from app.db import SessionLocal, engine
from app.models import Fund, Position, Price
from app.repositories.valuation import ValuationRepository
from scripts.seed_demo import AS_OF, FUND_CODE


@contextmanager
def count_queries() -> Iterator[list[str]]:
    """Record the SQL text of every statement sent to Oracle inside the block."""
    statements: list[str] = []

    def record(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


def positions_query(fund_id: int) -> Select[Position]:
    return select(Position).where(Position.fund_id == fund_id, Position.as_of_date == AS_OF)


def naive_total(session: Session, fund_id: int) -> Decimal:
    """1 query for the positions, then 2 more per position: 1 + 2N."""
    total = Decimal(0)
    for position in session.scalars(positions_query(fund_id)).all():
        _ = position.security.sector  # lazy load: one SELECT per position
        close = session.scalar(  # and one SELECT per position for its price
            select(Price.close).where(
                Price.security_id == position.security_id, Price.price_date == AS_OF
            )
        )
        if close is not None:
            total += position.quantity * close
    return total


def batched_total(session: Session, fund_id: int) -> Decimal:
    """Fetch related rows in bulk instead of one at a time: 3 queries, whatever N is."""
    positions = session.scalars(
        positions_query(fund_id).options(selectinload(Position.security))  # 1 query for all
    ).all()
    closes = dict(
        session.execute(  # 1 query for all prices: WHERE security_id IN (...)
            select(Price.security_id, Price.close).where(
                Price.security_id.in_([p.security_id for p in positions]),
                Price.price_date == AS_OF,
            )
        ).all()
    )
    total = Decimal(0)
    for position in positions:
        _ = position.security.sector  # already loaded, no query
        if position.security_id in closes:
            total += position.quantity * closes[position.security_id]
    return total


def join_total(session: Session, fund_id: int) -> Decimal:
    """Our repository: one SQL join, Oracle does the arithmetic."""
    rows = ValuationRepository(session).position_values(fund_id, AS_OF)
    return sum((row.market_value for row in rows if row.market_value is not None), Decimal(0))


def run(label: str, approach: Callable[[Session, int], Decimal], fund_id: int) -> None:
    with SessionLocal() as session, count_queries() as statements:  # fresh session: empty cache
        total = approach(session, fund_id)
    distinct = len(set(statements))
    print(f"{label:<8} queries: {len(statements):>2}  distinct SQL: {distinct}  total: {total}")


def main() -> None:
    with SessionLocal() as session:
        fund_id = session.scalars(select(Fund.id).where(Fund.code == FUND_CODE)).one()
    run("naive", naive_total, fund_id)
    run("batched", batched_total, fund_id)
    run("join", join_total, fund_id)


if __name__ == "__main__":
    main()
