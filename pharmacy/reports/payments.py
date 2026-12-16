"""The payments made to suppliers (WP09-B3; legacy FrmRptPayment)."""

import datetime as dt
from decimal import Decimal

from sqlalchemy.orm import Session

from pharmacy.db.models.purchase import SupplierPayment
from pharmacy.reports.export import Table
from pharmacy.services.purchase.payments import search_payments

HEADERS = (
    "Supplier",
    "Date",
    "Payment",
    "Mode",
    "Cheque/DD no",
    "Cheque date",
    "Bank",
    "Purchases paid",
    "Amount",
)
MODES = {"cash": "Cash", "cheque": "Cheque", "dd": "DD"}
ZERO = Decimal("0.00")


def payment_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    supplier_id: int | None = None,
) -> Table:
    """Payments by payment date, both days included, without cancelled ones.

    Each supplier's payments are followed by their total, then the grand total.
    """
    groups: dict[int, list[SupplierPayment]] = {}
    for payment in search_payments(session, supplier_id=supplier_id):
        if date_from <= payment.payment_date <= date_to:
            groups.setdefault(payment.supplier_id, []).append(payment)
    rows = []
    grand_total = ZERO
    for payments in sorted(
        groups.values(), key=lambda g: (g[0].supplier.name, g[0].id)
    ):
        name = payments[0].supplier.name
        total = sum((payment.amount for payment in payments), ZERO)
        rows.extend(_row(name, payment) for payment in payments)
        rows.append(_total_row(f"TOTAL {name}", total))
        grand_total += total
    rows.append(_total_row("TOTAL", grand_total))
    return Table(HEADERS, rows)


def _row(name: str, payment: SupplierPayment) -> tuple:
    paid = "; ".join(
        f"{line.purchase.number} ({line.purchase.invoice_number}): {line.amount}"
        for line in payment.lines
    )
    return (
        name,
        payment.payment_date,
        payment.number,
        MODES[payment.mode],
        payment.cheque_number,
        payment.cheque_date,
        payment.bank_name,
        paid,
        payment.amount,
    )


def _total_row(label: str, total: Decimal) -> tuple:
    return (label, *([None] * (len(HEADERS) - 2)), total)
