"""Record/cancel supplier payments without physically moving money (WP06-B5)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Account, Supplier
from pharmacy.db.models.purchase import Purchase, SupplierPayment, SupplierPaymentLine
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase.calculator import money
from pharmacy.services.purchase.supplier_outstanding import ZERO, purchase_dues
from pharmacy.services.security import activity


class PaymentMode(StrEnum):
    CASH = "cash"
    CHEQUE = "cheque"
    DD = "dd"


@dataclass(frozen=True)
class PaymentPart:
    purchase_id: int
    amount: Decimal


@dataclass(frozen=True)
class PaymentRequest:
    payment_date: dt.date
    supplier_id: int
    amount: Decimal
    parts: Sequence[PaymentPart]
    mode: PaymentMode = PaymentMode.CASH
    cheque_number: str = ""
    cheque_date: dt.date | None = None
    account_id: int | None = None


def save_payment(
    session: Session, user: User, request: PaymentRequest
) -> SupplierPayment:
    with unit_of_work(
        session,
        on_conflict="The supplier balance changed. Reopen it and retry the payment.",
    ):
        year = financial_year(request.payment_date)
        supplier = _lock_supplier_purchases(session, request.supplier_id)
        try:
            mode = PaymentMode(request.mode)
        except (TypeError, ValueError):
            raise InvalidInput("Choose cash, cheque or DD.") from None
        amount = _positive_amount(request.amount)
        cheque_number = clean_text(request.cheque_number, "cheque or DD number", 20)
        account = None
        if mode is PaymentMode.CASH:
            if (
                cheque_number
                or request.cheque_date is not None
                or request.account_id is not None
            ):
                raise InvalidInput("A cash payment has no cheque or bank details.")
        else:
            if (
                not cheque_number
                or request.cheque_date is None
                or request.account_id is None
            ):
                raise InvalidInput("Enter the cheque or DD number, date and bank.")
            financial_year(request.cheque_date)
            account = get_or_not_found(
                session, Account, request.account_id, "bank account"
            )
        if not request.parts:
            raise InvalidInput("Choose the purchases this payment pays.")
        dues = {row.purchase_id: row for row in purchase_dues(session, supplier.id)}
        if amount > sum((row.due for row in dues.values()), ZERO):
            raise InvalidInput("The payment is more than the supplier is owed.")
        parts, seen = [], set()
        for part in request.parts:
            if part.purchase_id in seen:
                raise InvalidInput("Choose each purchase only once.")
            seen.add(part.purchase_id)
            due = dues.get(part.purchase_id)
            if due is None:
                raise InvalidInput(
                    "Choose an active purchase belonging to this supplier."
                )
            allocated = _positive_amount(part.amount)
            if allocated > due.due:
                raise InvalidInput(f"Purchase {due.number} has only Rs {due.due} due.")
            parts.append(
                SupplierPaymentLine(purchase_id=part.purchase_id, amount=allocated)
            )
        if sum((part.amount for part in parts), ZERO) != amount:
            raise InvalidInput(
                "The selected purchase amounts must equal the payment amount."
            )
        payment = SupplierPayment(
            number=next_number(session, CounterName.PAYMENT, request.payment_date),
            financial_year=year,
            payment_date=request.payment_date,
            supplier_id=supplier.id,
            supplier_name=supplier.name,
            mode=mode.value,
            amount=amount,
            cheque_number=cheque_number,
            cheque_date=request.cheque_date,
            account_id=request.account_id,
            bank_name=account.name if account is not None else "",
            lines=parts,
        )
        session.add(payment)
        _log(session, user, "Save supplier payment", payment)
    return payment


def cancel_payment(session: Session, user: User, payment_id: int) -> SupplierPayment:
    """Undo an entry: retain its number/history and restore recorded dues only."""
    with unit_of_work(session, on_conflict="The payment changed. Open it again."):
        payment = payment_for_id(session, payment_id)
        _lock_supplier_purchases(session, payment.supplier_id)
        session.refresh(payment)
        if payment.is_cancelled:
            raise NotAllowed("This supplier payment is already cancelled.")
        payment.is_cancelled = True
        _log(session, user, "Cancel supplier payment", payment)
    return payment


def payment_for_id(session: Session, payment_id: int) -> SupplierPayment:
    payment = session.scalar(
        select(SupplierPayment)
        .where(SupplierPayment.id == payment_id)
        .options(selectinload(SupplierPayment.lines))
        .execution_options(populate_existing=True)
    )
    if payment is None:
        raise NotFound("That supplier payment was not found.")
    return payment


def search_payments(
    session: Session, *, supplier_id: int | None = None, include_cancelled: bool = False
) -> list[SupplierPayment]:
    query = select(SupplierPayment)
    if supplier_id is not None:
        query = query.where(SupplierPayment.supplier_id == supplier_id)
    if not include_cancelled:
        query = query.where(SupplierPayment.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(
                SupplierPayment.payment_date, SupplierPayment.id
            ).execution_options(populate_existing=True)
        )
    )


def _lock_supplier_purchases(session: Session, supplier_id: int) -> Supplier:
    # Serialize payments/cancellations for this supplier. Locking its purchase
    # rows also coordinates with purchase edits/cancels and purchase returns.
    session.execute(
        update(Supplier)
        .where(Supplier.id == supplier_id)
        .values(name=Supplier.name)
        .execution_options(synchronize_session=False)
    )
    supplier = session.get(Supplier, supplier_id, populate_existing=True)
    if supplier is None:
        raise NotFound("That supplier was not found.")
    session.execute(
        update(Purchase)
        .where(Purchase.supplier_id == supplier_id)
        .values(is_cancelled=Purchase.is_cancelled)
        .execution_options(synchronize_session=False)
    )
    return supplier


def _positive_amount(value: Decimal) -> Decimal:
    amount = money(value, "payment amount")
    if amount <= ZERO:
        raise InvalidInput("Enter a payment amount greater than 0.")
    return amount


def _log(session: Session, user: User, action: str, payment: SupplierPayment) -> None:
    activity.log(
        session,
        user,
        "supplier_payments",
        action,
        f"Payment {payment.number}, financial year {payment.financial_year}, Rs {payment.amount}",
    )
