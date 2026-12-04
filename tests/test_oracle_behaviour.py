"""Behaviour that only a real Oracle shows. These are why the tests don't use SQLite.

They go straight to the database, skipping Pydantic, to prove the constraints are the
last line of defence (for example against the batch load in Stage 9).
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Fund, Position, Security

ORA_CANNOT_INSERT_NULL = 1400
ORA_CHECK_CONSTRAINT_VIOLATED = 2290


def oracle_error_code(exc_info: pytest.ExceptionInfo[IntegrityError]) -> int:
    return exc_info.value.orig.args[0].code  # type: ignore[union-attr]


def test_empty_string_is_stored_as_null(db_session: Session) -> None:
    # SQLite and PostgreSQL would store '' happily; Oracle turns it into NULL,
    # so the NOT NULL constraint on name fails.
    db_session.add(Security(symbol="EMPTY", name="", sector="Energy", currency="USD"))

    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()

    assert oracle_error_code(exc_info) == ORA_CANNOT_INSERT_NULL


def test_unknown_sector_is_rejected_by_the_database(db_session: Session) -> None:
    db_session.add(Security(symbol="BAD", name="Bad Corp", sector="Crypto", currency="USD"))

    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()

    assert oracle_error_code(exc_info) == ORA_CHECK_CONSTRAINT_VIOLATED
    assert "CK_SECURITIES_SECTOR" in str(exc_info.value)  # named by our naming convention


def test_zero_quantity_is_rejected_by_the_database(db_session: Session) -> None:
    fund = Fund(code="F1", name="Fund", base_currency="USD")
    security = Security(symbol="S1", name="Security", sector="Energy", currency="USD")
    db_session.add(
        Position(fund=fund, security=security, quantity=Decimal(0), as_of_date=date(2026, 1, 2))
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()

    assert oracle_error_code(exc_info) == ORA_CHECK_CONSTRAINT_VIOLATED
