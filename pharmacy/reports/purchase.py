"""Purchase reports (WP12-B3). Saved amounts are added in Python.

Purchase dates are entry dates, as in `tax.bought_lines`. Returns use their
own return dates. Returns are shown separately from purchases. Line totals
exclude header charges and rounding. Return GST is shown for reference,
following the saved purchase-return amounts (HANDOFF WP06-B3).
"""

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.purchase import Purchase, PurchaseReturn
from pharmacy.reports.export import Table
from pharmacy.reports.tax import bought_lines
from pharmacy.services.numbering import financial_year

ZERO = Decimal("0.00")
AMOUNTS = (
    "gross",
    "discount",
    "taxable",
    "cgst",
    "sgst",
    "igst",
    "other_charges",
    "rounding",
    "net",
)
AMOUNT_HEADERS = (
    "Gross",
    "Discount",
    "Taxable",
    "CGST",
    "SGST",
    "IGST",
    "Other charges",
    "Rounding",
    "Net",
)


def _check_period(date_from: dt.date, date_to: dt.date) -> None:
    financial_year(date_from)
    financial_year(date_to)
    if date_from > date_to:
        raise InvalidInput("The start date must be on or before the end date.")


def _purchases(
    session: Session, date_from: dt.date, date_to: dt.date, supplier_id: int | None
) -> list[Purchase]:
    _check_period(date_from, date_to)
    query = select(Purchase).where(
        Purchase.is_cancelled.is_(False),
        Purchase.entry_date.between(date_from, date_to),
    )
    if supplier_id is not None:
        query = query.where(Purchase.supplier_id == supplier_id)
    return list(
        session.scalars(
            query.order_by(
                Purchase.entry_date, Purchase.financial_year, Purchase.number
            ).execution_options(populate_existing=True)
        )
    )


def _amounts(purchase: Purchase) -> tuple[Decimal, ...]:
    return tuple(getattr(purchase, name) for name in AMOUNTS)


def _totals(purchases: list[Purchase]) -> tuple[Decimal, ...]:
    return tuple(
        sum((getattr(row, name) for row in purchases), ZERO) for name in AMOUNTS
    )


def register_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> Table:
    """One row per active purchase, including invoice-level charges and rounding."""
    purchases = _purchases(session, date_from, date_to, supplier_id)
    rows = [
        (
            f"{row.financial_year}/{row.number}",
            row.entry_date,
            row.invoice_number,
            row.invoice_date,
            row.supplier_name,
            row.supplier_gstin,
            row.tax_mode,
            *_amounts(row),
        )
        for row in purchases
    ]
    rows.append(("Total", *([None] * 6), *_totals(purchases)))
    return Table(
        (
            "Purchase",
            "Entry date",
            "Invoice",
            "Invoice date",
            "Supplier",
            "GSTIN",
            "Tax mode",
            *AMOUNT_HEADERS,
        ),
        rows,
    )


LINE_HEADERS = (
    "Purchase",
    "Entry date",
    "Invoice",
    "Supplier",
    "Code",
    "Product",
    "Company",
    "Batch",
    "Expiry",
    "MRP",
    "Purchase rate",
    "Quantity",
    "Free",
    "Gross",
    "Discount",
    "Taxable",
    "CGST",
    "SGST",
    "IGST",
    "Total",
)


def ledger_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> Table:
    """Purchase items with saved batch, prices, quantities and tax amounts."""
    _check_period(date_from, date_to)
    rows = []
    for purchase, line in (
        (row.purchase, row.line)
        for row in bought_lines(session, date_from, date_to, supplier_id=supplier_id)
    ):
        rows.append(
            (
                f"{purchase.financial_year}/{purchase.number}",
                purchase.entry_date,
                purchase.invoice_number,
                purchase.supplier_name,
                line.product.code,
                line.product.name,
                line.product.company.name,
                line.batch_no,
                line.expiry_date,
                line.mrp,
                line.purchase_rate,
                line.quantity,
                line.free_quantity,
                line.gross,
                line.discount,
                line.taxable,
                line.cgst,
                line.sgst,
                line.igst,
                line.total,
            )
        )
    totals = tuple(
        sum((row[i] for row in rows), ZERO if i >= 13 else 0) for i in range(11, 20)
    )
    return Table(LINE_HEADERS, [*rows, ("Total", *([None] * 10), *totals)])


def supplierwise_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> Table:
    """Saved purchase amounts grouped by supplier identity, with a grand total."""
    purchases = _purchases(session, date_from, date_to, supplier_id)
    groups = defaultdict(list)
    for purchase in purchases:
        groups[purchase.supplier_id].append(purchase)
    rows = [
        (group[0].supplier.code, group[0].supplier.name, len(group), *_totals(group))
        for group in groups.values()
    ]
    rows.sort(key=lambda row: (row[1], row[0]))
    rows.append(("Total", None, len(purchases), *_totals(purchases)))
    return Table(("Supplier code", "Supplier", "Purchases", *AMOUNT_HEADERS), rows)


def return_ledger_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> Table:
    """Active purchase returns by return date, using saved return-line values."""
    _check_period(date_from, date_to)
    query = select(PurchaseReturn).where(
        PurchaseReturn.is_cancelled.is_(False),
        PurchaseReturn.return_date.between(date_from, date_to),
    )
    if supplier_id is not None:
        query = query.where(PurchaseReturn.supplier_id == supplier_id)
    returns = session.scalars(
        query.options(selectinload(PurchaseReturn.lines))
        .order_by(
            PurchaseReturn.return_date,
            PurchaseReturn.financial_year,
            PurchaseReturn.number,
        )
        .execution_options(populate_existing=True)
    )
    rows = []
    for returned in returns:
        for line in returned.lines:
            rows.append(
                (
                    f"{returned.financial_year}/{returned.number}",
                    returned.return_date,
                    returned.invoice_number,
                    returned.supplier_name,
                    line.product.code,
                    line.product.name,
                    line.product.company.name,
                    line.batch_no,
                    line.expiry_date,
                    line.mrp,
                    line.purchase_rate,
                    line.quantity,
                    line.free_quantity,
                    line.gross,
                    line.discount,
                    line.taxable,
                    line.cgst,
                    line.sgst,
                    line.igst,
                    line.total,
                )
            )
    totals = tuple(
        sum((row[i] for row in rows), ZERO if i >= 13 else 0) for i in range(11, 20)
    )
    return Table(
        ("Return", "Return date", *LINE_HEADERS[2:]),
        [*rows, ("Total", *([None] * 10), *totals)],
    )
