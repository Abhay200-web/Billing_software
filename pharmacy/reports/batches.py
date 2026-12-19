"""Batch, expiry, non-moving and zero-stock reports (WP12-B2; FR-STK-07 to 09).

These read the batches and the stock history and change nothing. The expiry
levels follow BR-02: a batch is "short" when it expires within
`expiry_warning_days` of today (90) and "urgent" within `urgent_expiry_days`
(30), using the same test as `allocate`; an expired batch is listed as such.
The zero-stock reset is not built (HANDOFF B30).
"""

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.reports.export import Table
from pharmacy.services.numbering import financial_year
from pharmacy.services.settings import get_int
from pharmacy.services.stock.posting import Reason

ZERO = Decimal("0.00")
_BATCH_HEADERS = (
    "Code",
    "Product",
    "Packing",
    "Batch",
    "Expiry",
    "MRP",
    "Purchase rate",
    "Sales rate",
    "PTR",
    "Stock",
    "Value",
    "Locked",
    "Entry date",
)


def _batches(
    session: Session,
    company_id: int | None,
    product_id: int | None,
    include_empty: bool,
) -> list[tuple[Product, Batch]]:
    query = select(Product, Batch).join(Batch, Batch.product_id == Product.id)
    if company_id is not None:
        query = query.where(Product.company_id == company_id)
    if product_id is not None:
        query = query.where(Product.id == product_id)
    if not include_empty:
        query = query.where(Batch.stock > 0)
    query = query.order_by(Product.name, Product.code, Batch.entry_date, Batch.id)
    return [
        (product, batch)
        for product, batch in session.execute(
            query.execution_options(populate_existing=True)
        )
    ]


def _batch_row(product: Product, batch: Batch) -> tuple:
    return (
        product.code,
        product.name,
        product.packing,
        batch.batch_no,
        batch.expiry_date,
        batch.mrp,
        batch.purchase_rate,
        batch.sales_rate,
        batch.ptr,
        batch.stock,
        batch.stock * batch.purchase_rate,
        "Yes" if batch.is_locked else "",
        batch.entry_date,
    )


def batch_details(
    session: Session,
    *,
    company_id: int | None = None,
    product_id: int | None = None,
    include_empty: bool = False,
) -> Table:
    """Every batch with stock (or all, with `include_empty`), and a total row."""
    rows = [
        _batch_row(product, batch)
        for product, batch in _batches(session, company_id, product_id, include_empty)
    ]
    quantity = sum(row[9] for row in rows)
    value = sum((row[10] for row in rows), ZERO)
    rows.append(("Total", "", "", "", None, "", "", "", "", quantity, value, "", None))
    return Table(_BATCH_HEADERS, rows)


def productwise_batchwise(
    session: Session,
    *,
    company_id: int | None = None,
    include_empty: bool = False,
) -> Table:
    """The batches under each product, with a total for each product."""
    groups: dict[int, list[tuple[Product, Batch]]] = defaultdict(list)
    for product, batch in _batches(session, company_id, None, include_empty):
        groups[product.id].append((product, batch))
    rows, quantity, value = [], 0, ZERO
    for pairs in groups.values():
        product = pairs[0][0]
        for _, batch in pairs:
            rows.append(_batch_row(product, batch))
        stock = sum(batch.stock for _, batch in pairs)
        worth = sum((batch.stock * batch.purchase_rate for _, batch in pairs), ZERO)
        rows.append(
            (product.code, f"Total {product.name}", "", "", None, "", "", "", "")
            + (stock, worth, "", None)
        )
        quantity += stock
        value += worth
    rows.append(("Total", "", "", "", None, "", "", "", "", quantity, value, "", None))
    return Table(_BATCH_HEADERS, rows)


def expiry_level(
    expiry: dt.date | None, today: dt.date, warning_days: int, urgent_days: int
) -> str:
    """ "Expired", "Urgent", "Short" or "" (the test `allocate` uses)."""
    if expiry is None:
        return ""
    if expiry < today:
        return "Expired"
    if expiry < today + dt.timedelta(days=urgent_days):
        return "Urgent"
    if expiry < today + dt.timedelta(days=warning_days):
        return "Short"
    return ""


def expiry_report(
    session: Session,
    today: dt.date,
    *,
    company_id: int | None = None,
    include_expired: bool = True,
) -> Table:
    """Batches with stock that are expired, urgent or short, soonest first."""
    financial_year(today)
    warning = get_int(session, "expiry_warning_days")
    urgent = get_int(session, "urgent_expiry_days")
    found = []
    for product, batch in _batches(session, company_id, None, False):
        level = expiry_level(batch.expiry_date, today, warning, urgent)
        if level and (include_expired or level != "Expired"):
            found.append((batch.expiry_date, product, batch, level))
    found.sort(key=lambda item: (item[0], item[1].name, item[2].id))
    rows = [
        (
            product.code,
            product.name,
            product.packing,
            batch.batch_no,
            batch.expiry_date,
            (batch.expiry_date - today).days,
            level,
            batch.stock,
            batch.stock * batch.purchase_rate,
        )
        for _, product, batch, level in found
    ]
    rows.append(
        (
            "Total",
            "",
            "",
            "",
            None,
            "",
            "",
            sum(row[7] for row in rows),
            sum((row[8] for row in rows), ZERO),
        )
    )
    return Table(
        (
            "Code",
            "Product",
            "Packing",
            "Batch",
            "Expiry",
            "Days left",
            "Level",
            "Stock",
            "Value",
        ),
        rows,
    )


def non_moving(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    company_id: int | None = None,
) -> Table:
    """Products with stock that were not sold between the two dates.

    ASSUMPTION (HANDOFF B30): "non-moving" means no sale in the period. The
    nearest expiry of the stock on hand is shown beside each product, as the
    old form combined non-moving and short-expiry items.
    """
    for day in (date_from, date_to):
        financial_year(day)
    if date_from > date_to:
        raise InvalidInput("The start date must be on or before the end date.")
    sold_in_period, last_sale = set(), {}
    for product_id, day in session.execute(
        select(Batch.product_id, StockMovement.moved_on)
        .join(Batch, Batch.id == StockMovement.batch_id)
        .where(StockMovement.reason == Reason.SALE.value, StockMovement.change < 0)
    ):
        if date_from <= day <= date_to:
            sold_in_period.add(product_id)
        if day <= date_to and (
            product_id not in last_sale or day > last_sale[product_id]
        ):
            last_sale[product_id] = day
    nearest: dict[int, dt.date] = {}
    for product, batch in _batches(session, company_id, None, False):
        if batch.expiry_date is not None and (
            product.id not in nearest or batch.expiry_date < nearest[product.id]
        ):
            nearest[product.id] = batch.expiry_date
    rows = []
    for product in _products(session, company_id):
        if product.stock <= 0 or product.id in sold_in_period:
            continue
        rows.append(
            (
                product.code,
                product.name,
                product.packing,
                product.stock,
                product.stock * product.purchase_rate,
                last_sale.get(product.id),
                nearest.get(product.id),
            )
        )
    return Table(
        (
            "Code",
            "Product",
            "Packing",
            "Stock",
            "Value",
            "Last sale",
            "Nearest expiry",
        ),
        rows,
    )


def _products(session: Session, company_id: int | None) -> list[Product]:
    query = select(Product).order_by(Product.name, Product.code)
    if company_id is not None:
        query = query.where(Product.company_id == company_id)
    return list(session.scalars(query.execution_options(populate_existing=True)))


def zero_stock(session: Session, *, company_id: int | None = None) -> Table:
    """Products whose stock is 0 or less."""
    rows = [
        (product.code, product.name, product.packing, product.stock)
        for product in _products(session, company_id)
        if product.stock <= 0
    ]
    return Table(("Code", "Product", "Packing", "Stock"), rows)


def short_items(session: Session, *, company_id: int | None = None) -> Table:
    """Products below their reorder level (the old "short items list")."""
    rows = [
        (
            product.code,
            product.name,
            product.packing,
            product.stock,
            product.reorder_level,
            product.reorder_level - product.stock,
        )
        for product in _products(session, company_id)
        if product.reorder_level > 0 and product.stock < product.reorder_level
    ]
    return Table(
        ("Code", "Product", "Packing", "Stock", "Reorder level", "Short by"), rows
    )
