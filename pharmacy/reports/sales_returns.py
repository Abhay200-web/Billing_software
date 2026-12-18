"""Sales return reports (WP11-B2; legacy notewise sales return and register).

Only active returns count: cancelled ones are left out. Amounts are the ones
saved on each return (HANDOFF WP08-B1): the product value after the bill's
discount and rounding split, and GST only when the whole bill came back.
Everything here only reads.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.sales import SalesReturn
from pharmacy.reports.export import Table
from pharmacy.reports.sales import SalesFilter, add_up_bills, sales_bills

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class ReturnTotal:
    returns: int
    product_value: Decimal
    cgst: Decimal
    sgst: Decimal
    net: Decimal


def sales_returns(session: Session, wanted: SalesFilter) -> list[SalesReturn]:
    """Active returns dated in the period, in return order.

    The date is the return's own date. Customer, salesman, route and cash or
    credit are those of the original bill. Company and product limits are not
    supported: use the lines of a return for that.
    """
    query = (
        select(SalesReturn)
        .join(Bill, Bill.id == SalesReturn.bill_id)
        .where(
            SalesReturn.is_cancelled.is_(False),
            SalesReturn.return_date.between(wanted.date_from, wanted.date_to),
        )
        .options(selectinload(SalesReturn.lines))
        .order_by(
            SalesReturn.return_date, SalesReturn.financial_year, SalesReturn.number
        )
        .execution_options(populate_existing=True)
    )
    for column, value in (
        (Bill.customer_id, wanted.customer_id),
        (Bill.salesman_id, wanted.salesman_id),
        (Bill.route_id, wanted.route_id),
        (Bill.is_cash, wanted.is_cash),
    ):
        if value is not None:
            query = query.where(column == value)
    return list(session.scalars(query))


def add_up_returns(rows: Iterable[SalesReturn]) -> ReturnTotal:
    every = list(rows)
    return ReturnTotal(
        returns=len(every),
        product_value=sum((row.product_value for row in every), _ZERO),
        cgst=sum((row.cgst for row in every), _ZERO),
        sgst=sum((row.sgst for row in every), _ZERO),
        net=sum((row.net for row in every), _ZERO),
    )


def net_sales(session: Session, wanted: SalesFilter) -> tuple[Decimal, Decimal]:
    """(bills' net amounts, returns' net amounts) for the same filter.

    Subtract the second from the first for sales less returns. Existing sales
    reports are unchanged and never subtract returns on their own.
    """
    bills = add_up_bills(sales_bills(session, wanted))
    return bills.net, add_up_returns(sales_returns(session, wanted)).net


def _number(row: SalesReturn) -> str:
    return f"{row.financial_year}/{row.number}"


def _kind(row: SalesReturn) -> str:
    return "Cash" if row.is_cash else "Credit"


REGISTER_HEADERS = (
    "Return",
    "Date",
    "Bill no",
    "Bill date",
    "Customer",
    "Cash/Credit",
    "Whole bill",
    "Product value",
    "CGST",
    "SGST",
    "Net",
)


def register_table(session: Session, wanted: SalesFilter) -> Table:
    """One row for each return, then the total."""
    rows = sales_returns(session, wanted)
    body = [
        (
            _number(row),
            row.return_date,
            f"{row.bill_financial_year}/{row.bill_number}",
            row.bill_date,
            row.customer_name,
            _kind(row),
            "Yes" if row.full_bill else "No",
            row.product_value,
            row.cgst,
            row.sgst,
            row.net,
        )
        for row in rows
    ]
    total = add_up_returns(rows)
    body.append(
        ("TOTAL", *([None] * 6), total.product_value, total.cgst, total.sgst, total.net)
    )
    return Table(REGISTER_HEADERS, body)


LEDGER_HEADERS = ("Customer", *REGISTER_HEADERS[:4], *REGISTER_HEADERS[7:])


def ledger_table(session: Session, wanted: SalesFilter) -> Table:
    """Returns grouped by the customer on the bill, each group totalled."""
    groups: dict[str, list[SalesReturn]] = {}
    for row in sales_returns(session, wanted):
        groups.setdefault(row.customer_name, []).append(row)
    body: list[tuple] = []
    for name in sorted(groups):
        for row in groups[name]:
            body.append(
                (
                    name,
                    _number(row),
                    row.return_date,
                    f"{row.bill_financial_year}/{row.bill_number}",
                    row.bill_date,
                    row.product_value,
                    row.cgst,
                    row.sgst,
                    row.net,
                )
            )
        sub = add_up_returns(groups[name])
        body.append(
            (f"TOTAL {name}", None, None, None, None)
            + (sub.product_value, sub.cgst, sub.sgst, sub.net)
        )
    total = add_up_returns(row for rows in groups.values() for row in rows)
    body.append(
        ("TOTAL", None, None, None, None)
        + (total.product_value, total.cgst, total.sgst, total.net)
    )
    return Table(LEDGER_HEADERS, body)


NOTEWISE_HEADERS = (
    "Return",
    "Date",
    "Bill no",
    "Customer",
    "Product",
    "Batch",
    "Quantity",
    "Free",
    "Product value",
    "CGST",
    "SGST",
    "Total",
)


def notewise_table(session: Session, wanted: SalesFilter) -> Table:
    """Each return's lines, followed by that return's total, then the grand total."""
    body: list[tuple] = []
    rows = sales_returns(session, wanted)
    for row in rows:
        for line in row.lines:
            body.append(
                (
                    _number(row),
                    row.return_date,
                    f"{row.bill_financial_year}/{row.bill_number}",
                    row.customer_name,
                    line.product.name,
                    line.batch_no,
                    line.quantity,
                    line.free_quantity,
                    line.product_value,
                    line.cgst,
                    line.sgst,
                    line.total,
                )
            )
        body.append(
            (f"TOTAL {_number(row)}", *([None] * 7))
            + (row.product_value, row.cgst, row.sgst, row.net)
        )
    total = add_up_returns(rows)
    body.append(
        ("TOTAL", *([None] * 7), total.product_value, total.cgst, total.sgst, total.net)
    )
    return Table(NOTEWISE_HEADERS, body)
