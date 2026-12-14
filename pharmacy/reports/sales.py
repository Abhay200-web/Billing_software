"""Sales report queries (WP11-B1; SRS 3.9). Everything here only reads.

Every sales report takes its lines from `sales_lines` and adds them up with
`total_by` or `add_up`. Amounts are the ones saved on the lines. Two amounts
belong to a whole bill and are in no line: its bill discount (rupees off the
total) and its rounding to a whole rupee. Read them from `row.bill`.

Cancelled bills are left out. Sales returns are not subtracted until WP08.
"""

import datetime as dt
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.masters import Product

_ZERO = Decimal("0.00")
_Key = TypeVar("_Key", bound=Hashable)


@dataclass(frozen=True)
class SalesFilter:
    """Bill dates, both days included. None means everyone."""

    date_from: dt.date
    date_to: dt.date
    company_id: int | None = None
    customer_id: int | None = None
    salesman_id: int | None = None
    route_id: int | None = None  # the shop's "region"


@dataclass(frozen=True)
class SalesLine:
    bill: Bill
    line: BillLine
    product: Product  # its company is the one it belongs to today


@dataclass(frozen=True)
class SalesTotal:
    quantity: int
    free_quantity: int
    gross: Decimal  # before any discount and tax
    discount: Decimal
    taxable: Decimal
    tax: Decimal
    total: Decimal  # taxable and tax


def sales_lines(session: Session, wanted: SalesFilter) -> list[SalesLine]:
    """The sold lines that match everything given, in bill order.

    Salesman and route are the bill's, not the customer's of today.
    """
    query = (
        select(Bill, BillLine, Product)
        .join(BillLine, BillLine.bill_id == Bill.id)
        .join(Product, Product.id == BillLine.product_id)
        .options(joinedload(Product.company))
        .where(
            Bill.is_cancelled.is_(False),
            Bill.bill_date.between(wanted.date_from, wanted.date_to),
        )
        .order_by(Bill.bill_date, Bill.financial_year, Bill.number, BillLine.line_no)
        .execution_options(populate_existing=True)
    )
    for column, value in (
        (Product.company_id, wanted.company_id),
        (Bill.customer_id, wanted.customer_id),
        (Bill.salesman_id, wanted.salesman_id),
        (Bill.route_id, wanted.route_id),
    ):
        if value is not None:
            query = query.where(column == value)
    return [SalesLine(*row) for row in session.execute(query)]


def add_up(rows: Iterable[SalesLine]) -> SalesTotal:
    lines = [row.line for row in rows]
    discount = sum((line.item_discount + line.discount for line in lines), _ZERO)
    taxable = sum((line.taxable for line in lines), _ZERO)
    tax = sum((line.cgst + line.sgst for line in lines), _ZERO)
    return SalesTotal(
        quantity=sum(line.quantity for line in lines),
        free_quantity=sum(line.free_quantity for line in lines),
        gross=taxable + discount,
        discount=discount,
        taxable=taxable,
        tax=tax,
        total=taxable + tax,
    )


def total_by(
    rows: Iterable[SalesLine], key: Callable[[SalesLine], _Key]
) -> dict[_Key, SalesTotal]:
    """One total for each value of `key`, in the order first met.

    For example, by company: `total_by(rows, lambda row: row.product.company)`.
    """
    groups: dict[_Key, list[SalesLine]] = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return {name: add_up(group) for name, group in groups.items()}
