"""Receive money from a customer and cancel a receipt (WP09-B1; FR-RCP-01 to 03).

A receipt pays the customer's unpaid credit bills, oldest first (Q15). It can
never be more than the customer owes. A cheque or DD counts as paid when it is
entered. One receipt or cancel is one unit of work: the receipt, the bills, the
log and any SMS are saved together, or nothing is.

With the `sms_receipts` setting on, saving queues a text to the customer's
phone (FR-INT-01) and cancelling removes it if it has not been sent.

Not built here: opening (old unpaid) bills, a link to the bank list, discount
at payment (Q22) and credit note adjustment (WP08).
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.common.money import round_rupees
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer, Salesman
from pharmacy.db.models.receipts import Receipt, ReceiptBill
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.integrations import sms
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.security import activity
from pharmacy.services.settings import get_bool

SCREEN_RECEIPTS = "receipts"
_ZERO = Decimal("0.00")
_HIGHEST_AMOUNT = Decimal("9999999999.99")


class ReceiptMode(StrEnum):
    CASH = "cash"
    CHEQUE = "cheque"
    DD = "dd"


@dataclass(frozen=True)
class ReceiptRequest:
    receipt_date: dt.date
    customer_id: int
    amount: Decimal
    mode: ReceiptMode = ReceiptMode.CASH
    cheque_number: str = ""  # also the DD number
    cheque_date: dt.date | None = None  # needed for a cheque or DD
    bank_name: str = ""
    bank_charges: Decimal = _ZERO
    salesman_id: int | None = None  # None: the customer's
    paper_number: str = ""  # from the shop's receipt book


def owing_bills(session: Session, *conditions: ColumnElement[bool]) -> list[Bill]:
    """Credit bills that still have money owing, oldest first."""
    query = (
        select(Bill)
        .where(
            Bill.is_cash.is_(False),
            Bill.is_cancelled.is_(False),
            Bill.is_settled.is_(False),
            *conditions,
        )
        .order_by(Bill.bill_date, Bill.financial_year, Bill.number)
        .execution_options(populate_existing=True)
    )
    return [bill for bill in session.scalars(query) if bill.net > bill.amount_received]


def unpaid_bills(session: Session, customer_id: int) -> list[Bill]:
    """The customer's bills that still have money owing, oldest first."""
    return owing_bills(session, Bill.customer_id == customer_id)


def amount_owed(session: Session, customer_id: int) -> Decimal:
    """What the customer still has to pay on all bills."""
    bills = unpaid_bills(session, customer_id)
    return sum((bill.net - bill.amount_received for bill in bills), _ZERO)


def mode_totals(
    session: Session, date_from: dt.date, date_to: dt.date
) -> dict[ReceiptMode, Decimal]:
    """Money received by cash, cheque and DD, by receipt date (FR-RCP-04).

    Both days are included. A cheque counts whether or not it has cleared.
    """
    totals = dict.fromkeys(ReceiptMode, _ZERO)
    query = select(Receipt.mode, Receipt.amount).where(
        Receipt.is_cancelled.is_(False),
        Receipt.receipt_date.between(date_from, date_to),
    )
    for mode, amount in session.execute(query):
        totals[ReceiptMode(mode)] += amount
    return totals


def save_receipt(session: Session, user: User, request: ReceiptRequest) -> Receipt:
    """Save the receipt and take it off the oldest unpaid bills."""
    with unit_of_work(
        session,
        on_conflict="Another receipt was saved just now. Save this receipt again.",
    ):
        receipt = _receipt(session, request)
        # Reserving the number first locks the database, so two receipts cannot
        # pay the same money on a bill.
        receipt.number = next_number(session, CounterName.RECEIPT, receipt.receipt_date)
        owed = amount_owed(session, receipt.customer.id)
        _pay_bills(session, receipt)
        session.add(receipt)
        _log(session, user, "Save receipt", receipt)
        if get_bool(session, "sms_receipts"):
            text = (
                f"{_sms_start(receipt)} Balance Rs {owed - receipt.amount}. Thank you."
            )
            sms.add_message_if_mobile(session, user, receipt.customer.phone, text)
    return receipt


def cancel_receipt(session: Session, user: User, receipt_id: int) -> Receipt:
    """Put the money back as owing on the bills, and keep the receipt."""
    with unit_of_work(session):
        receipt = locked_receipt(session, receipt_id)
        if receipt.is_cancelled:
            raise NotAllowed("This receipt is already cancelled.")
        for part in receipt.bills:
            bill = session.get(Bill, part.bill_id, populate_existing=True)
            bill.amount_received -= part.amount
            bill.is_settled = bill.amount_received >= bill.net
        receipt.is_cancelled = True
        _log(session, user, "Cancel receipt", receipt)
        sms.drop_waiting(session, user, _sms_start(receipt))
    return receipt


def locked_receipt(session: Session, receipt_id: int) -> Receipt:
    """The saved receipt, locked so that nobody else can change it meanwhile.

    Call it inside a unit of work.
    """
    # Writing first locks the database.
    session.execute(
        update(Receipt)
        .where(Receipt.id == receipt_id)
        .values(is_cancelled=Receipt.is_cancelled)
        .execution_options(synchronize_session=False)
    )
    receipt = session.get(Receipt, receipt_id, populate_existing=True)
    if receipt is None:
        raise NotFound("The receipt was not found.")
    return receipt


def _receipt(session: Session, request: ReceiptRequest) -> Receipt:
    """Check what was typed and fill a new receipt, without number or bills."""
    try:
        mode = ReceiptMode(request.mode)
    except ValueError as error:
        raise InvalidInput("Choose cash, cheque or DD.") from error

    amount = _money(request.amount, "amount")
    if amount <= 0:
        raise InvalidInput("Enter an amount more than 0.")

    cheque_number = clean_text(request.cheque_number, "cheque or DD number", 20)
    bank_name = clean_text(request.bank_name, "bank name", 50)
    if mode is ReceiptMode.CASH:
        if cheque_number or bank_name or request.cheque_date:
            raise InvalidInput("A cash receipt has no cheque or DD details.")
    elif request.cheque_date is None:
        raise InvalidInput("Enter the date on the cheque or DD.")

    customer = get_or_not_found(session, Customer, request.customer_id, "customer")
    salesman_id = request.salesman_id or customer.salesman_id
    if salesman_id is not None:
        get_or_not_found(session, Salesman, salesman_id, "salesman")

    return Receipt(
        financial_year=financial_year(request.receipt_date),
        receipt_date=request.receipt_date,
        customer=customer,
        salesman_id=salesman_id,
        paper_number=clean_text(request.paper_number, "receipt book number", 10),
        mode=mode.value,
        amount=amount,
        bank_charges=_money(request.bank_charges, "bank charges"),
        cheque_number=cheque_number,
        cheque_date=request.cheque_date,
        bank_name=bank_name,
    )


def _money(value: Decimal, label: str) -> Decimal:
    """Refuse a wrong amount. It is never rounded without the user knowing."""
    rounded = round_rupees(value)
    if rounded != Decimal(value):
        raise InvalidInput(f"The {label} can have at most 2 decimals.")
    if not 0 <= rounded <= _HIGHEST_AMOUNT:
        raise InvalidInput(f"The {label} must be from 0 to {_HIGHEST_AMOUNT}.")
    return rounded


def _pay_bills(session: Session, receipt: Receipt) -> None:
    bills = unpaid_bills(session, receipt.customer.id)
    owed = sum((bill.net - bill.amount_received for bill in bills), _ZERO)
    if receipt.amount > owed:
        raise InvalidInput(
            f"{receipt.customer.name} owes Rs {owed}. "
            f"The receipt of Rs {receipt.amount} is more than that."
        )
    left = receipt.amount
    for bill in bills:
        paid = min(left, bill.net - bill.amount_received)
        bill.amount_received += paid
        bill.is_settled = bill.amount_received >= bill.net
        receipt.bills.append(ReceiptBill(bill=bill, amount=paid))
        left -= paid
        if not left:
            break


def _sms_start(receipt: Receipt) -> str:
    """The part of the message that names the receipt."""
    return (
        f"Received Rs {receipt.amount}, receipt {receipt.number} "
        f"dated {receipt.receipt_date:%d-%m-%Y}."
    )


def _log(session: Session, user: User, action: str, receipt: Receipt) -> None:
    numbers = ", ".join(str(part.bill.number) for part in receipt.bills)
    activity.log(
        session,
        user,
        SCREEN_RECEIPTS,
        action,
        f"receipt {receipt.number} ({receipt.mode}), {receipt.customer.name}, "
        f"Rs {receipt.amount}, bills {numbers}",
    )
