"""Supplier dues from active purchases, payments and purchase returns (WP06-B5).

Active supplier debit notes deduct their allocated discount (HANDOFF B20).
Read saved document amounts and sum Decimal rupees in Python, not SQL.
"""

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Supplier
from pharmacy.db.models.purchase import (
    Purchase,
    PurchaseReturn,
    SupplierDebitNote,
    SupplierDebitNoteLine,
    SupplierPayment,
    SupplierPaymentLine,
)

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class PurchaseDue:
    purchase_id: int
    supplier_id: int
    number: int
    financial_year: int
    entry_date: dt.date
    purchase_total: Decimal
    paid: Decimal
    returned: Decimal
    debited: Decimal = ZERO

    @property
    def due(self) -> Decimal:
        return self.purchase_total - self.paid - self.returned - self.debited


@dataclass(frozen=True)
class SupplierOwed:
    supplier_id: int
    name: str
    owed: Decimal


def purchase_dues(
    session: Session, supplier_id: int | None = None
) -> list[PurchaseDue]:
    query = select(Purchase).where(Purchase.is_cancelled.is_(False))
    if supplier_id is not None:
        query = query.where(Purchase.supplier_id == supplier_id)
    purchases = list(
        session.scalars(
            query.order_by(Purchase.entry_date, Purchase.id).execution_options(
                populate_existing=True
            )
        )
    )
    if not purchases:
        return []
    ids = [purchase.id for purchase in purchases]
    paid: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for purchase_id, amount in session.execute(
        select(SupplierPaymentLine.purchase_id, SupplierPaymentLine.amount)
        .join(SupplierPayment, SupplierPaymentLine.payment_id == SupplierPayment.id)
        .where(
            SupplierPayment.is_cancelled.is_(False),
            SupplierPaymentLine.purchase_id.in_(ids),
        )
    ):
        paid[purchase_id] += amount
    returned: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for purchase_id, amount in session.execute(
        select(PurchaseReturn.purchase_id, PurchaseReturn.net).where(
            PurchaseReturn.is_cancelled.is_(False), PurchaseReturn.purchase_id.in_(ids)
        )
    ):
        returned[purchase_id] += amount
    debited: dict[int, Decimal] = defaultdict(lambda: ZERO)
    # ASSUMPTION B20: discount only; accountant confirmation pending.
    for purchase_id, amount in session.execute(
        select(SupplierDebitNoteLine.purchase_id, SupplierDebitNoteLine.amount)
        .join(SupplierDebitNote, SupplierDebitNoteLine.note_id == SupplierDebitNote.id)
        .where(
            SupplierDebitNote.is_cancelled.is_(False),
            SupplierDebitNoteLine.purchase_id.in_(ids),
        )
    ):
        debited[purchase_id] += amount
    return [
        PurchaseDue(
            purchase.id,
            purchase.supplier_id,
            purchase.number,
            purchase.financial_year,
            purchase.entry_date,
            purchase.net,
            paid[purchase.id],
            returned[purchase.id],
            debited[purchase.id],
        )
        for purchase in purchases
    ]


def amount_owed(session: Session, supplier_id: int) -> Decimal:
    return sum((row.due for row in purchase_dues(session, supplier_id)), ZERO)


def supplier_outstanding(session: Session) -> list[SupplierOwed]:
    """Balances by supplier, retaining negative credits rather than hiding them."""
    totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for row in purchase_dues(session):
        totals[row.supplier_id] += row.due
    suppliers = session.scalars(
        select(Supplier)
        .where(Supplier.id.in_(list(totals)))
        .order_by(Supplier.name, Supplier.id)
    )
    return [
        SupplierOwed(supplier.id, supplier.name, totals[supplier.id])
        for supplier in suppliers
    ]
