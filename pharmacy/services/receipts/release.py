"""Old unpaid bills and releases (WP09-B4, FR-REC-04).

A customer may have a number of days to pay. When a credit bill is older than
that, billing warns. An administrator can release the customer, which lets one
bill through without the warning. Every release is listed.

Legacy: billduecheck.bas, FrmRptRelease and the Release box of frmcustomer.
"""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer
from pharmacy.db.models.receipts import CustomerRelease
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator

SCREEN_RELEASE = "release"
# The legacy program ignored a balance of Rs 5 or less.
_SMALL_BALANCE = Decimal("5.00")


def overdue_since(
    session: Session,
    customer: Customer,
    today: dt.date,
    *,
    except_bill_id: int | None = None,
) -> dt.date | None:
    """The date of the oldest credit bill unpaid for too long, or None."""
    # 0 days means no limit, like a credit limit of 0. The legacy program
    # treated 0 as "any unpaid bill"; most of its customers had 0.
    if customer.credit_days <= 0:
        return None
    query = (
        select(Bill.bill_date, Bill.net, Bill.amount_received)
        .where(
            Bill.customer_id == customer.id,
            Bill.is_cash.is_(False),
            Bill.is_cancelled.is_(False),
            Bill.is_settled.is_(False),
            Bill.bill_date <= today - dt.timedelta(days=customer.credit_days),
        )
        .order_by(Bill.bill_date)
    )
    if except_bill_id is not None:
        query = query.where(Bill.id != except_bill_id)
    for bill_date, net, received in session.execute(query):
        if net - received > _SMALL_BALANCE:
            return bill_date
    return None


def release_customer(
    session: Session, user: User, customer_id: int, *, today: dt.date | None = None
) -> CustomerRelease:
    """Let the customer's next bill through without the warning. Administrator only."""
    with unit_of_work(session):
        actor = require_administrator(session, user)
        customer = get_or_not_found(session, Customer, customer_id, "customer")
        customer.released = True
        release = CustomerRelease(
            customer=customer,
            released_on=today or dt.date.today(),
            released_by_id=actor.id,
        )
        session.add(release)
        _log(session, actor, "Release customer", customer)
    return release


def withdraw_release(session: Session, user: User, customer_id: int) -> None:
    """Take back a release that has not been used. It stays in the list."""
    with unit_of_work(session):
        actor = require_administrator(session, user)
        customer = get_or_not_found(session, Customer, customer_id, "customer")
        if customer.released:
            customer.released = False
            _log(session, actor, "Withdraw release", customer)


def release_list(
    session: Session, from_date: dt.date, to_date: dt.date
) -> list[CustomerRelease]:
    """The releases given in these days, by customer name, with the customer."""
    return list(
        session.scalars(
            select(CustomerRelease)
            .join(CustomerRelease.customer)
            .options(joinedload(CustomerRelease.customer))
            .where(CustomerRelease.released_on.between(from_date, to_date))
            .order_by(Customer.name, CustomerRelease.released_on)
        )
    )


def _log(session: Session, user: User, action: str, customer: Customer) -> None:
    activity.log(
        session, user, SCREEN_RELEASE, action, f"{customer.code} {customer.name}"
    )
