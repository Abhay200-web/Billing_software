"""Billed items, "More reports" and "Summary reports" (WP11-B3; SRS 3.9).

The two old "wise" screens group the sold lines (More) or the bills (Summary) by
the levels the user ticks, with a total after each group. `levels` is the order
of the groups, outermost first. Every report is a `Table`, so a screen, a print
and an Excel file all use the same rows. The report in `frmrptpurret` (Q14) is
the billwise sales report in `sales.py`.
"""

from collections.abc import Callable, Sequence
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Route, Salesman
from pharmacy.reports.export import Table
from pharmacy.reports.sales import (
    SalesFilter,
    SalesLine,
    add_up,
    add_up_bills,
    sales_bills,
    sales_lines,
    total_by,
)

_ZERO = Decimal("0.00")
LINE_LEVELS = ("salesman", "route", "customer", "company", "product")
BILL_LEVELS = ("salesman", "route", "customer")


def _names(session: Session, model) -> dict[int, str]:
    return {row.id: row.name for row in session.scalars(select(model))}


def _check(levels: Sequence[str], allowed: tuple[str, ...]) -> None:
    if len(set(levels)) != len(levels) or not set(levels) <= set(allowed):
        raise InvalidInput(f"Group by any of {', '.join(allowed)}, each once.")


def _bill_keys(session: Session) -> dict[str, Callable[[Bill], str]]:
    salesmen, routes = _names(session, Salesman), _names(session, Route)
    return {
        "salesman": lambda bill: salesmen.get(bill.salesman_id, "NO SALESMAN"),
        "route": lambda bill: routes.get(bill.route_id, "NO ROUTE"),
        "customer": lambda bill: bill.customer_name,
    }


def _nest(rows, levels, keys, total, leaf, width, depth=0):
    """Rows for the table: a heading, the group, and its total, level by level."""
    if depth == len(levels):
        return [leaf(row) for row in rows]
    out = []
    for name, group in sorted(total_by(rows, keys[levels[depth]], list).items()):
        out.append(("  " * depth + f"{levels[depth].upper()}: {name}", *[None] * width))
        out += _nest(group, levels, keys, total, leaf, width, depth + 1)
        out.append(("  " * depth + f"TOTAL {name}", *total(group)))
    return out


def wise_lines(
    session: Session, wanted: SalesFilter, levels: Sequence[str] = ()
) -> Table:
    """ "More reports": the sold lines, grouped by `levels`, each group totalled."""
    _check(levels, LINE_LEVELS)
    salesmen, routes = _names(session, Salesman), _names(session, Route)
    keys = {
        "salesman": lambda row: salesmen.get(row.bill.salesman_id, "NO SALESMAN"),
        "route": lambda row: routes.get(row.bill.route_id, "NO ROUTE"),
        "customer": lambda row: row.bill.customer_name,
        "company": lambda row: row.product.company.name,
        "product": lambda row: row.product.name,
    }

    def leaf(row: SalesLine):
        line = row.line
        return (
            "",
            row.bill.bill_date,
            f"{row.bill.financial_year}/{row.bill.number}",
            row.product.name,
            line.batch_no,
            line.quantity,
            line.free_quantity,
            line.rate,
            line.taxable,
            line.cgst + line.sgst,
            line.taxable + line.cgst + line.sgst,
        )

    def total(rows):
        t = add_up(rows)
        blank = (None, None, None, None)  # date, bill, product, batch
        return (*blank, t.quantity, t.free_quantity, None, t.taxable, t.tax, t.total)

    rows = sales_lines(session, wanted)
    body = _nest(rows, levels, keys, total, leaf, 10)
    body.append(("TOTAL", *total(rows)))
    headers = (
        "Group",
        "Date",
        "Bill",
        "Product",
        "Batch",
        "Quantity",
        "Free",
        "Rate",
        "Taxable",
        "Tax",
        "Total",
    )
    return Table(headers, body)


def wise_bills(
    session: Session, wanted: SalesFilter, levels: Sequence[str] = ()
) -> Table:
    """ "Summary reports": the bills, grouped by `levels`, each group totalled."""
    _check(levels, BILL_LEVELS)
    keys = _bill_keys(session)

    def leaf(bill: Bill):
        return (
            "",
            bill.bill_date,
            f"{bill.financial_year}/{bill.number}",
            bill.customer_name,
            "Cash" if bill.is_cash else "Credit",
            bill.net,
        )

    def total(bills):
        return (None, None, None, None, add_up_bills(bills).net)

    bills = sales_bills(session, wanted)
    body = _nest(bills, levels, keys, total, leaf, 5)
    body.append(("TOTAL", *total(bills)))
    return Table(("Group", "Date", "Bill", "Customer", "Type", "Net amount"), body)


def billed_items(session: Session, wanted: SalesFilter) -> Table:
    """Each product sold in the period with the pieces billed (free included)
    and up to three of the batches it was sold from (legacy frmnewprodlist)."""
    sold: dict[int, list[SalesLine]] = {}
    for row in sales_lines(session, wanted):
        sold.setdefault(row.product.id, []).append(row)
    rows = []
    for group in sold.values():
        product = group[0].product
        batches = list(dict.fromkeys(row.line.batch_no for row in group))[:3]
        rows.append(
            (
                product.company.name,
                product.code,
                product.name,
                product.packing,
                sum(row.line.quantity + row.line.free_quantity for row in group),
                ", ".join(batches),
            )
        )
    rows.sort(key=lambda row: (row[0], row[2], row[1]))
    headers = ("Company", "Code", "Product", "Packing", "Quantity", "Batches")
    return Table(headers, rows)
