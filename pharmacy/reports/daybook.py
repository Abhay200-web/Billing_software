"""Temporary day book: one day's cash in and out (WP13-B2, FR-ACC-03).

Legacy form FrmTmpDaybook. It reads the shop's own documents, so it needs no
accounts transfer. Money is in rupees (decision D15).
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.purchase import SupplierPayment
from pharmacy.db.models.receipts import Receipt
from pharmacy.reports.export import Table
from pharmacy.services.purchase.payments import PaymentMode
from pharmacy.services.receipts.receipts import ReceiptMode
from pharmacy.services.settings import get_text

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class DaybookLine:
    description: str
    amount: Decimal


@dataclass(frozen=True)
class Daybook:
    day: dt.date
    opening: Decimal
    received: list[DaybookLine]  # cash sales (one total), then cash receipts
    paid: list[DaybookLine]  # cash paid to suppliers

    @property
    def total_received(self) -> Decimal:
        return sum((line.amount for line in self.received), ZERO)

    @property
    def total_paid(self) -> Decimal:
        return sum((line.amount for line in self.paid), ZERO)

    @property
    def closing(self) -> Decimal:
        return self.opening + self.total_received - self.total_paid


def _cash_in(session: Session, before: dt.date | None, day: dt.date | None):
    """Cash sales and cash receipts, up to the day before `before`, or on `day`."""
    bills = select(Bill).where(Bill.is_cancelled.is_(False), Bill.is_cash.is_(True))
    receipts = select(Receipt).where(
        Receipt.is_cancelled.is_(False), Receipt.mode == ReceiptMode.CASH.value
    )
    payments = select(SupplierPayment).where(
        SupplierPayment.is_cancelled.is_(False),
        SupplierPayment.mode == PaymentMode.CASH.value,
    )
    if day is not None:
        bills = bills.where(Bill.bill_date == day)
        receipts = receipts.where(Receipt.receipt_date == day)
        payments = payments.where(SupplierPayment.payment_date == day)
    else:
        bills = bills.where(Bill.bill_date < before)
        receipts = receipts.where(Receipt.receipt_date < before)
        payments = payments.where(SupplierPayment.payment_date < before)
    return (
        list(session.scalars(bills.order_by(Bill.id))),
        list(session.scalars(receipts.order_by(Receipt.id))),
        list(session.scalars(payments.order_by(SupplierPayment.id))),
    )


def daybook(session: Session, day: dt.date) -> Daybook:
    """The opening cash is the `cash_opening_balance` setting plus all cash
    sales and receipts, less cash paid to suppliers, on earlier days."""
    bills, receipts, payments = _cash_in(session, day, None)
    opening = (
        Decimal(get_text(session, "cash_opening_balance"))
        + sum((bill.net for bill in bills), ZERO)
        + sum((receipt.amount for receipt in receipts), ZERO)
        - sum((payment.amount for payment in payments), ZERO)
    )
    bills, receipts, payments = _cash_in(session, None, day)
    received = []
    if bills:
        total = sum((bill.net for bill in bills), ZERO)
        received.append(DaybookLine("CASH SALES", total))
    received += [
        DaybookLine(receipt.customer.name, receipt.amount) for receipt in receipts
    ]
    paid = [DaybookLine(payment.supplier_name, payment.amount) for payment in payments]
    return Daybook(day, opening, received, paid)


def daybook_table(book: Daybook) -> Table:
    """Receipts and expenses side by side, as the old printout."""
    rows = [("OPENING BALANCE", book.opening, None)]
    rows += [(line.description, line.amount, None) for line in book.received]
    rows += [(line.description, None, line.amount) for line in book.paid]
    rows.append(("TOTAL", book.opening + book.total_received, book.total_paid))
    rows.append(("CLOSING CASH BALANCE", book.closing, None))
    return Table(("Description", "Receipt", "Expense"), rows)
