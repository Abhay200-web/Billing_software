"""Transactional document numbers, grouped by financial year (WP02-B2).

Call inside the document's unit_of_work and pass the document date. This
helper never commits, logs a document, or resets/decrements an issued number.
Cash and credit bills both use CounterName.BILL.
"""

import datetime as dt
from enum import StrEnum

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.settings import Counter


class CounterName(StrEnum):
    BILL = "bill"
    PURCHASE = "purchase"
    PURCHASE_ORDER = "purchase_order"
    PURCHASE_RETURN = "purchase_return"
    RECEIPT = "receipt"
    CREDIT_NOTE = "credit_note"
    DEBIT_NOTE = "debit_note"
    CLAIM = "claim"
    PAYMENT = "payment"
    EXCESS = "excess"
    SHORTAGE = "shortage"
    SUPPLIER_DEBIT_NOTE = "supplier_debit_note"
    RETURN = "return"
    COMPANY_RETURN = "company_return"
    DAMAGE = "damage"


def financial_year(document_date: dt.date) -> int:
    """Return the start year: April 2026 through March 2027 returns 2026."""
    if not isinstance(document_date, dt.date) or isinstance(document_date, dt.datetime):
        raise InvalidInput("Enter the document date as a date, without a time.")
    year = document_date.year - (document_date.month < 4)
    if year < 1:
        raise InvalidInput(
            "The document date is outside the supported financial years."
        )
    return year


def next_number(
    session: Session, counter_name: str | CounterName, document_date: dt.date
) -> int:
    """Reserve the next plain integer in the caller's document transaction.

    A committed number is never reused. An uncommitted reservation rolls back
    with the document. Use the year plus series plus number for uniqueness;
    bill tables share one series across cash/credit. No SQL max/count is used.
    If the database refuses the transaction due to competing writes, the
    caller must roll back and retry the entire document, not only this helper.
    """
    try:
        name = CounterName(counter_name)
    except (TypeError, ValueError) as error:
        raise InvalidInput("Choose a known document number series.") from error
    year = financial_year(document_date)
    matches = (Counter.name == name.value, Counter.financial_year == year)
    increment = (
        update(Counter)
        .where(*matches)
        .values(last_number=Counter.last_number + 1)
        .execution_options(synchronize_session=False)
    )

    # Updating first takes the database's write/row lock; the following read
    # cannot race another writer. It also starts a physical SQLite transaction
    # before the savepoint, so first-use reservations can be rolled back.
    if session.execute(increment).rowcount == 0:
        try:
            with session.begin_nested():
                session.add(
                    Counter(name=name.value, financial_year=year, last_number=0)
                )
                session.flush()
        except IntegrityError:
            # Another transaction may have created this series/year first.
            # Undo only that insert, not any of the caller's document work.
            if session.scalar(select(Counter.name).where(*matches)) is None:
                raise
        session.execute(increment)

    return session.execute(select(Counter.last_number).where(*matches)).scalar_one()
