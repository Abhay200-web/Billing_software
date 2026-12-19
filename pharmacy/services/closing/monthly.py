"""Roll the product stock and sales figures forward (WP14-B2, FR-CLS-02)."""

import datetime as dt

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.masters import Product
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Setting
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.security import activity

_CLOSE_DATE = "closing.monthly_close_date"


def last_monthly_close_date(session: Session) -> dt.date | None:
    saved = session.scalar(select(Setting.value).where(Setting.key == _CLOSE_DATE))
    return dt.date.fromisoformat(saved) if saved is not None else None


def close_month(session: Session, user: User, close_date: dt.date) -> None:
    """Save each product's rollover, the closing date and the audit entry together."""
    if type(close_date) is not dt.date:
        raise InvalidInput("Enter the monthly closing date.")
    month_start = close_date.replace(day=1)
    with unit_of_work(session):
        # Take the SQLite write lock before reading the date or sales totals.
        # This also serializes the first close, when the date row is absent.
        session.execute(
            update(Setting)
            .where(Setting.key == _CLOSE_DATE)
            .values(value=Setting.value)
        )
        last_close = last_monthly_close_date(session)
        if last_close is not None and month_start <= last_close:
            raise NotAllowed("Choose a month after the last monthly closing.")

        sales = (
            select(func.sum(BillLine.quantity))
            .join(Bill, Bill.id == BillLine.bill_id)
            .where(
                BillLine.product_id == Product.id,
                Bill.is_cancelled.is_(False),
                Bill.bill_date.between(month_start, close_date),
            )
            .correlate(Product)
            .scalar_subquery()
        )
        session.execute(
            update(Product)
            .values(
                two_months_ago_opening_stock=Product.last_month_opening_stock,
                last_month_opening_stock=Product.opening_stock,
                opening_stock=Product.stock,
                last_month_sales=func.coalesce(sales, 0),
            )
            .execution_options(synchronize_session="fetch")
        )
        if last_close is None:
            session.add(Setting(key=_CLOSE_DATE, value=close_date.isoformat()))
        else:
            session.execute(
                update(Setting)
                .where(Setting.key == _CLOSE_DATE)
                .values(value=close_date.isoformat())
            )
        activity.log(
            session,
            user,
            "sales_closing",
            "Close monthly sales",
            close_date.isoformat(),
        )
