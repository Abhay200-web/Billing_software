"""Find items, bills and receipts (WP07-B4; FR-BIL-15).

Legacy forms: FrmSearchItem and FrmBillSearch. Everything here only reads.
Cancelled bills and receipts are found too; check `is_cancelled` when showing.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer, Product
from pharmacy.db.models.purchase import Purchase, PurchaseLine
from pharmacy.db.models.receipts import Receipt, ReceiptBill
from pharmacy.db.models.stock import Batch
from pharmacy.services.masters.products import search_products
from pharmacy.services.stock.batches import batches_for_product


@dataclass(frozen=True)
class ItemBatch:
    batch: Batch
    supplier_name: str  # empty when the batch did not come from a purchase entry


def search_items(
    session: Session,
    text: str = "",
    *,
    company_id: int | None = None,
    supplier_id: int | None = None,
    in_stock_only: bool = False,
) -> list[Product]:
    """Products by part of the code or name, sorted by name.

    With a supplier: only products ever bought from that supplier.
    """
    products = search_products(session, text, company_id)
    if supplier_id is not None:
        bought = set(
            session.scalars(
                select(PurchaseLine.product_id)
                .join(Purchase)
                .where(Purchase.supplier_id == supplier_id)
            )
        )
        products = [product for product in products if product.id in bought]
    if in_stock_only:
        # Asked of the database: another PC may have sold since we last read.
        stocked = set(session.scalars(select(Product.id).where(Product.stock > 0)))
        products = [product for product in products if product.id in stocked]
    return products


def item_batches(
    session: Session, product_id: int, *, in_stock_only: bool = True
) -> list[ItemBatch]:
    """One product's batches, oldest first, with who supplied each."""
    suppliers = dict(
        session.execute(
            select(PurchaseLine.batch_id, Purchase.supplier_name)
            .join(Purchase)
            .where(PurchaseLine.product_id == product_id)
        ).all()
    )
    return [
        ItemBatch(batch, suppliers.get(batch.id, ""))
        for batch in batches_for_product(
            session, product_id, in_stock_only=in_stock_only
        )
    ]


def search_bills(
    session: Session,
    *,
    number: int | None = None,
    customer_name: str = "",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    salesman_id: int | None = None,
) -> list[Bill]:
    """Bills that match everything given, newest first.

    A number can be found once in each financial year.
    """
    query = (
        select(Bill)
        .order_by(Bill.bill_date.desc(), Bill.financial_year.desc(), Bill.number.desc())
        .execution_options(populate_existing=True)
    )
    if number is not None:
        query = query.where(Bill.number == number)
    if name := customer_name.strip():
        query = query.where(Bill.customer_name.contains(name, autoescape=True))
    if date_from is not None:
        query = query.where(Bill.bill_date >= date_from)
    if date_to is not None:
        query = query.where(Bill.bill_date <= date_to)
    if salesman_id is not None:
        query = query.where(Bill.salesman_id == salesman_id)
    return list(session.scalars(query))


def search_receipts(
    session: Session,
    *,
    number: int | None = None,
    customer_name: str = "",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
) -> list[Receipt]:
    """Receipts that match everything given, newest first."""
    query = (
        select(Receipt)
        .order_by(
            Receipt.receipt_date.desc(),
            Receipt.financial_year.desc(),
            Receipt.number.desc(),
        )
        .execution_options(populate_existing=True)
    )
    if number is not None:
        query = query.where(Receipt.number == number)
    if name := customer_name.strip():
        query = query.join(Customer).where(
            Customer.name.contains(name, autoescape=True)
        )
    if date_from is not None:
        query = query.where(Receipt.receipt_date >= date_from)
    if date_to is not None:
        query = query.where(Receipt.receipt_date <= date_to)
    return list(session.scalars(query))


def bill_payments(session: Session, bill_id: int) -> list[tuple[Receipt, Decimal]]:
    """The receipts that paid this bill, and how much of each, oldest first.

    Cancelled receipts paid nothing, so they are left out.
    """
    rows = session.execute(
        select(Receipt, ReceiptBill.amount)
        .join(ReceiptBill, ReceiptBill.receipt_id == Receipt.id)
        .where(ReceiptBill.bill_id == bill_id, Receipt.is_cancelled.is_(False))
        .order_by(Receipt.receipt_date, Receipt.financial_year, Receipt.number)
    )
    return [(receipt, amount) for receipt, amount in rows]
