"""Cheques and DDs waiting for the bank (WP09-B2; FR-RCP-05).

Legacy forms: FRMBRS (mark cleared) and FrmRptnotdeposited.
"""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import NotAllowed
from pharmacy.db.models.receipts import Receipt
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.receipts.receipts import (
    SCREEN_RECEIPTS,
    ReceiptMode,
    locked_receipt,
)
from pharmacy.services.security import activity


def cheques(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    include_cleared: bool = False,
) -> list[Receipt]:
    """Cheques and DDs by the date written on them, both days included."""
    query = (
        select(Receipt)
        .where(
            Receipt.mode != ReceiptMode.CASH.value,
            Receipt.is_cancelled.is_(False),
            Receipt.cheque_date.between(date_from, date_to),
        )
        .order_by(Receipt.cheque_date, Receipt.financial_year, Receipt.number)
        .execution_options(populate_existing=True)
    )
    if not include_cleared:
        query = query.where(Receipt.cleared_date.is_(None))
    return list(session.scalars(query))


def _apply_cleared_date(
    session: Session, user: User, receipt_id: int, cleared_date: dt.date | None
) -> Receipt:
    """Change one receipt's cleared date. Call it inside a unit of work."""
    receipt = locked_receipt(session, receipt_id)
    if receipt.is_cancelled:
        raise NotAllowed("This receipt is cancelled.")
    if receipt.mode == ReceiptMode.CASH.value:
        raise NotAllowed("A cash receipt has no cheque to clear.")
    receipt.cleared_date = cleared_date
    cleared = f"cleared {cleared_date}" if cleared_date else "not cleared"
    activity.log(
        session,
        user,
        SCREEN_RECEIPTS,
        "Cheque cleared date",
        f"receipt {receipt.number} ({receipt.mode}), {receipt.customer.name}, "
        f"Rs {receipt.amount}, {cleared}",
    )
    return receipt


def set_cleared_date(
    session: Session, user: User, receipt_id: int, cleared_date: dt.date | None
) -> Receipt:
    """Note the day the bank paid. None undoes a wrong entry."""
    with unit_of_work(session):
        return _apply_cleared_date(session, user, receipt_id, cleared_date)


def set_cleared_dates(
    session: Session, user: User, changes: dict[int, dt.date | None]
) -> list[Receipt]:
    """Save every changed row of the bank reconciliation screen at once.

    `changes` maps a receipt id to its new cleared date (None undoes it). If any
    row is refused, none is saved.
    """
    with unit_of_work(session):
        return [
            _apply_cleared_date(session, user, receipt_id, cleared_date)
            for receipt_id, cleared_date in changes.items()
        ]
