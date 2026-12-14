"""GST registers (WP13-B4; FR-TAX-01). Everything here only reads.

Sales tax register: `sales_bills` in `reports/sales.py` (each bill has the
customer, GSTIN, taxable value, tax and net amount).
Sales by tax rate: `total_by(sales_lines(...), gst_percent, add_up_tax)`.
Purchases by tax rate: the same with `bought_lines`. Exempted is rate 0.
One register row per bill or purchase and rate:
`total_by(rows, lambda row: (row.bill, gst_percent(row)), add_up_tax)`.

Purchase other charges and rounding, and a bill's discount and rounding, are
in no line. Sales returns are not subtracted until WP08, nor purchase returns
until they are built.
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.purchase import Purchase, PurchaseLine
from pharmacy.reports.sales import SalesLine
from pharmacy.services.purchase.calculator import TaxMode

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class BoughtLine:
    purchase: Purchase
    line: PurchaseLine


@dataclass(frozen=True)
class TaxTotal:
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal  # purchases only: bills charge CGST and SGST (Q19)

    @property
    def tax(self) -> Decimal:
        return self.cgst + self.sgst + self.igst

    @property
    def total(self) -> Decimal:
        return self.taxable + self.tax


def bought_lines(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> list[BoughtLine]:
    """Purchased lines by entry date, both days included, as the old register
    did. Cancelled purchases are left out."""
    query = (
        select(Purchase, PurchaseLine)
        .join(PurchaseLine, PurchaseLine.purchase_id == Purchase.id)
        .where(
            Purchase.is_cancelled.is_(False),
            Purchase.entry_date.between(date_from, date_to),
        )
        .order_by(
            Purchase.entry_date,
            Purchase.financial_year,
            Purchase.number,
            PurchaseLine.line_no,
        )
        .execution_options(populate_existing=True)
    )
    if supplier_id is not None:
        query = query.where(Purchase.supplier_id == supplier_id)
    return [BoughtLine(*row) for row in session.execute(query)]


def gst_percent(row: SalesLine | BoughtLine) -> Decimal:
    """The line's whole GST rate, for example 5 for 2.5 + 2.5.

    A purchase line saves every rate of its tax code, so an IGST invoice is
    read from the IGST rate, not the sum.
    """
    if isinstance(row, BoughtLine) and row.purchase.tax_mode == TaxMode.IGST:
        return row.line.igst_percent
    return row.line.cgst_percent + row.line.sgst_percent


def add_up_tax(rows: Iterable[SalesLine | BoughtLine]) -> TaxTotal:
    lines = [row.line for row in rows]
    return TaxTotal(
        taxable=sum((line.taxable for line in lines), _ZERO),
        cgst=sum((line.cgst for line in lines), _ZERO),
        sgst=sum((line.sgst for line in lines), _ZERO),
        igst=sum((getattr(line, "igst", _ZERO) for line in lines), _ZERO),
    )
