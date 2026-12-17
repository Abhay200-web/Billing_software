"""Supplier debit notes (WP06-B5); amounts follow HANDOFF B20."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.purchase import SupplierDebitNote, SupplierDebitNoteLine
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import clean_text
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase.calculator import money
from pharmacy.services.purchase.payments import _lock_supplier_purchases
from pharmacy.services.purchase.supplier_outstanding import ZERO, purchase_dues
from pharmacy.services.security import activity


@dataclass(frozen=True)
class DebitNoteAmounts:
    full_amount: Decimal
    discount: Decimal
    final_amount: Decimal

    @property
    def debt_reduction(self) -> Decimal:
        # ASSUMPTION B20: discount only; accountant confirmation pending.
        return self.discount


def calculate_debit_note(full_amount: Decimal, discount: Decimal) -> DebitNoteAmounts:
    """Keep the note's final value separate from its reduction of supplier debt."""
    full_amount = money(full_amount, "full amount")
    discount = money(discount, "discount")
    if discount > full_amount:
        raise InvalidInput("The discount cannot exceed the full amount.")
    return DebitNoteAmounts(full_amount, discount, full_amount - discount)


@dataclass(frozen=True)
class DebitNotePart:
    purchase_id: int
    amount: Decimal


@dataclass(frozen=True)
class DebitNoteRequest:
    note_date: dt.date
    supplier_id: int
    full_amount: Decimal
    discount: Decimal
    parts: Sequence[DebitNotePart]
    description: str = ""


def save_debit_note(
    session: Session, user: User, request: DebitNoteRequest
) -> SupplierDebitNote:
    with unit_of_work(
        session,
        on_conflict="The supplier balance changed. Reopen it and retry the debit note.",
    ):
        year = financial_year(request.note_date)
        supplier = _lock_supplier_purchases(session, request.supplier_id)
        amounts = calculate_debit_note(request.full_amount, request.discount)
        if amounts.full_amount == ZERO:
            raise InvalidInput("Enter a full amount greater than 0.")
        description = clean_text(request.description, "description", 50)
        dues = {row.purchase_id: row for row in purchase_dues(session, supplier.id)}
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
            if request.note_date < due.entry_date:
                raise InvalidInput(
                    "The debit note date cannot be before the purchase entry date."
                )
            allocated = money(part.amount, "allocated discount")
            if allocated <= ZERO:
                raise InvalidInput("Enter an allocated discount greater than 0.")
            if allocated > due.due:
                raise InvalidInput(f"Purchase {due.number} has only Rs {due.due} due.")
            parts.append(
                SupplierDebitNoteLine(purchase_id=part.purchase_id, amount=allocated)
            )
        if sum((part.amount for part in parts), ZERO) != amounts.debt_reduction:
            raise InvalidInput("The selected purchase amounts must equal the discount.")
        saved = SupplierDebitNote(
            number=next_number(
                session, CounterName.SUPPLIER_DEBIT_NOTE, request.note_date
            ),
            financial_year=year,
            note_date=request.note_date,
            supplier_id=supplier.id,
            supplier_name=supplier.name,
            description=description,
            full_amount=amounts.full_amount,
            discount=amounts.discount,
            final_amount=amounts.final_amount,
            lines=parts,
        )
        session.add(saved)
        _log(session, user, "Save supplier debit note", saved)
    return saved


def cancel_debit_note(session: Session, user: User, note_id: int) -> SupplierDebitNote:
    with unit_of_work(session, on_conflict="The debit note changed. Open it again."):
        saved = debit_note_for_id(session, note_id)
        _lock_supplier_purchases(session, saved.supplier_id)
        session.refresh(saved)
        if saved.is_cancelled:
            raise NotAllowed("This supplier debit note is already cancelled.")
        saved.is_cancelled = True
        _log(session, user, "Cancel supplier debit note", saved)
    return saved


def debit_note_for_id(session: Session, note_id: int) -> SupplierDebitNote:
    saved = session.scalar(
        select(SupplierDebitNote)
        .where(SupplierDebitNote.id == note_id)
        .options(selectinload(SupplierDebitNote.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("That supplier debit note was not found.")
    return saved


def search_debit_notes(
    session: Session, *, supplier_id: int | None = None, include_cancelled: bool = False
) -> list[SupplierDebitNote]:
    query = select(SupplierDebitNote)
    if supplier_id is not None:
        query = query.where(SupplierDebitNote.supplier_id == supplier_id)
    if not include_cancelled:
        query = query.where(SupplierDebitNote.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(
                SupplierDebitNote.note_date, SupplierDebitNote.id
            ).execution_options(populate_existing=True)
        )
    )


def _log(session: Session, user: User, action: str, note: SupplierDebitNote) -> None:
    activity.log(
        session,
        user,
        "supplier_debit_notes",
        action,
        f"Debit note {note.financial_year}/{note.number}, discount Rs {note.discount}",
    )
