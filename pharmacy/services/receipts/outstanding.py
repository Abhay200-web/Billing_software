"""Who owes money and for how long (WP09-B3; FR-REC-01 to 03, FR-RCP-06).

Legacy forms: frmoutstanding, frmAgewiseOutstanding, FrmRptCustomerLedger and
frmrptreceipt. Everything here only reads.

Not built here: credit and debit notes (WP08) and opening balances in the
ledger, and the report of payments to suppliers (WP06-B5).
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer
from pharmacy.db.models.receipts import Receipt
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.receipts.receipts import ReceiptMode, owing_bills

_ZERO = Decimal("0.00")
# FR-REC-02: up to 35 days, 36 to 60, 61 to 90, and over 90.
AGE_LIMITS = (35, 60, 90)


@dataclass(frozen=True)
class CustomerDue:
    customer: Customer
    bills: tuple[Bill, ...]  # the unpaid ones, oldest first
    aging: tuple[Decimal, ...]  # one amount for each age group
    total: Decimal


@dataclass(frozen=True)
class LedgerEntry:
    entry_date: dt.date
    kind: str  # "bill" or "receipt"
    number: int
    billed: Decimal
    paid: Decimal
    balance: Decimal  # owed after this entry


@dataclass(frozen=True)
class CustomerLedger:
    brought_forward: Decimal  # owed before the first day asked for
    entries: tuple[LedgerEntry, ...]
    balance: Decimal  # owed at the end of the last day


def outstanding(
    session: Session,
    as_on: dt.date,
    *,
    customer_id: int | None = None,
    salesman_id: int | None = None,
    route_id: int | None = None,
) -> list[CustomerDue]:
    """What each customer owes on bills dated up to `as_on`, by name.

    The age of a bill is counted up to `as_on`. The amount still owed is what
    it is today, as in the old program. Salesman and route are the bill's.
    """
    conditions = [Bill.bill_date <= as_on]
    if customer_id is not None:
        conditions.append(Bill.customer_id == customer_id)
    if salesman_id is not None:
        conditions.append(Bill.salesman_id == salesman_id)
    if route_id is not None:
        conditions.append(Bill.route_id == route_id)

    bills_of: dict[int, list[Bill]] = {}
    for bill in owing_bills(session, *conditions):
        bills_of.setdefault(bill.customer_id, []).append(bill)

    rows = []
    for owner_id, bills in bills_of.items():
        aging = [_ZERO] * (len(AGE_LIMITS) + 1)
        for bill in bills:
            age = (as_on - bill.bill_date).days
            group = sum(age > limit for limit in AGE_LIMITS)
            aging[group] += bill.net - bill.amount_received
        customer = session.get(Customer, owner_id)
        rows.append(CustomerDue(customer, tuple(bills), tuple(aging), sum(aging)))
    return sorted(rows, key=lambda row: (row.customer.name.lower(), row.customer.id))


def customer_ledger(
    session: Session, customer_id: int, date_from: dt.date, date_to: dt.date
) -> CustomerLedger:
    """Every bill and receipt of one customer, with the balance after each.

    A cash bill is shown as billed and paid at once.
    """
    get_or_not_found(session, Customer, customer_id, "customer")
    bills = session.scalars(
        select(Bill)
        .where(
            Bill.customer_id == customer_id,
            Bill.is_cancelled.is_(False),
            Bill.bill_date <= date_to,
        )
        .execution_options(populate_existing=True)
    )
    # On one day, bills come before receipts.
    rows = [
        (
            bill.bill_date,
            0,
            bill.financial_year,
            bill.number,
            bill.net,
            bill.net if bill.is_cash else _ZERO,
        )
        for bill in bills
    ]
    rows += [
        (
            receipt.receipt_date,
            1,
            receipt.financial_year,
            receipt.number,
            _ZERO,
            receipt.amount,
        )
        for receipt in receipt_register(
            session, dt.date.min, date_to, customer_id=customer_id
        )
    ]

    balance = brought_forward = _ZERO
    entries = []
    for entry_date, order, _year, number, billed, paid in sorted(rows):
        balance += billed - paid
        if entry_date < date_from:
            brought_forward = balance
            continue
        kind = "receipt" if order else "bill"
        entries.append(LedgerEntry(entry_date, kind, number, billed, paid, balance))
    return CustomerLedger(brought_forward, tuple(entries), balance)


def receipt_register(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    customer_id: int | None = None,
    mode: ReceiptMode | None = None,
) -> list[Receipt]:
    """Receipts by receipt date, both days included, without cancelled ones."""
    query = (
        select(Receipt)
        .where(
            Receipt.is_cancelled.is_(False),
            Receipt.receipt_date.between(date_from, date_to),
        )
        .order_by(Receipt.receipt_date, Receipt.financial_year, Receipt.number)
        .execution_options(populate_existing=True)
    )
    if customer_id is not None:
        query = query.where(Receipt.customer_id == customer_id)
    if mode is not None:
        query = query.where(Receipt.mode == mode.value)
    return list(session.scalars(query))
