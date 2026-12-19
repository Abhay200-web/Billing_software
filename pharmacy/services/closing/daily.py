"""Persist the billing date and daily sales closures (WP14-B1, FR-CLS-01)."""

import datetime as dt
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import BusinessError, InvalidInput, NotAllowed
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Setting
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.backup import local
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator

_BILL_DATE = "closing.bill_date"
_SCREEN = "sales_closing"


def _closed_key(day: dt.date) -> str:
    return f"closing.closed.{day.isoformat()}"


def current_billing_date(session: Session, *, today: dt.date | None = None) -> dt.date:
    saved = session.scalar(select(Setting.value).where(Setting.key == _BILL_DATE))
    return (
        dt.date.fromisoformat(saved)
        if saved is not None
        else (today or dt.date.today())
    )


def change_billing_date_to_today(
    session: Session, user: User, *, today: dt.date | None = None
) -> dt.date:
    day = today or dt.date.today()
    with unit_of_work(session):
        changed = session.execute(
            update(Setting)
            .where(Setting.key == _BILL_DATE)
            .values(value=day.isoformat())
        )
        if changed.rowcount == 0:
            session.add(Setting(key=_BILL_DATE, value=day.isoformat()))
        activity.log(session, user, _SCREEN, "Change billing date", day.isoformat())
    return day


def is_day_closed(session: Session, day: dt.date) -> bool:
    return (
        session.scalar(select(Setting.key).where(Setting.key == _closed_key(day)))
        is not None
    )


def require_open_day(session: Session, day: dt.date) -> None:
    """Call after acquiring the transaction's write lock."""
    if is_day_closed(session, day):
        raise NotAllowed(
            f"Sales for {day.isoformat()} are closed. Choose an open date."
        )


def reopen_sales_day(session: Session, user: User, day: dt.date) -> None:
    """Take back a mistaken close so bills can be dated that day again.

    Administrator only. It does not change the billing date and takes no
    backup. Later closed days stay closed; their figures were taken before the
    reopen, so the activity log row is the record of what happened.
    """
    if type(day) is not dt.date:
        raise InvalidInput("Enter the date to reopen.")
    with unit_of_work(session):
        actor = require_administrator(session, user)
        removed = session.execute(
            delete(Setting).where(Setting.key == _closed_key(day))
        )
        if removed.rowcount == 0:
            raise NotAllowed(f"Sales for {day.isoformat()} are not closed.")
        activity.log(session, actor, _SCREEN, "Reopen daily sales", day.isoformat())


def close_sales_day(
    session: Session, user: User, day: dt.date, *, today: dt.date | None = None
) -> Path:
    """Close the displayed billing date and return the path of its local backup."""
    with unit_of_work(session):
        # Take the write lock before reading, as bill numbering does. The
        # lock also covers first use, when there is no billing date row yet.
        date_row = session.execute(
            update(Setting).where(Setting.key == _BILL_DATE).values(value=Setting.value)
        )
        if day != current_billing_date(session, today=today):
            raise InvalidInput(
                "The billing date changed. Reload it before closing sales."
            )
        if is_day_closed(session, day):
            raise NotAllowed(f"Sales for {day.isoformat()} are already closed.")
        if date_row.rowcount == 0:
            session.add(Setting(key=_BILL_DATE, value=day.isoformat()))
        session.add(Setting(key=_closed_key(day), value=day.isoformat()))
        activity.log(session, user, _SCREEN, "Close daily sales", day.isoformat())

    # The online backup can only see committed data, including the closure.
    try:
        return local.create_local_backup(session, user)
    except BusinessError as error:
        raise InvalidInput(
            f"Sales for {day.isoformat()} are closed, but the local backup failed. "
            f"{error.message} Run a local backup again."
        ) from error
