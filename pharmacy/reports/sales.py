"""Sales report queries (WP11-B1 and B2; SRS 3.9). Everything here only reads.

Every sales report takes its lines from `sales_lines` and adds them up with
`total_by` or `add_up`. Amounts are the ones saved on the lines. Two amounts
belong to a whole bill and are in no line: its bill discount (rupees off the
total) and its rounding to a whole rupee. Read them from `row.bill`.

Reports about what was sold use `sales_lines`; reports about money per bill
(cash and credit, ledgers, register, customer-wise) use `sales_bills`, whose
totals are the saved net amounts.

Cancelled bills are left out unless asked for, and never added up. Sales
returns are not subtracted until WP08.
"""

import datetime as dt
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.masters import Product

_ZERO = Decimal("0.00")
_Key = TypeVar("_Key", bound=Hashable)
_Row = TypeVar("_Row")
_Total = TypeVar("_Total")


@dataclass(frozen=True)
class SalesFilter:
    """Bill dates, both days included. None means everyone."""

    date_from: dt.date
    date_to: dt.date
    company_id: int | None = None
    customer_id: int | None = None
    salesman_id: int | None = None
    route_id: int | None = None  # the shop's "region"
    is_cash: bool | None = None
    low_margin: bool = False  # only products ticked "low margin"
    product_id: int | None = None
    division_id: int | None = None
    batch_no: str | None = None  # as written on the bill line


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


@dataclass(frozen=True)
class BillTotal:
    bills: int  # not counting cancelled ones
    cancelled: int
    first_number: int | None
    last_number: int | None  # both count cancelled bills too
    cash: Decimal
    credit: Decimal
    bill_discount: Decimal
    net: Decimal  # cash and credit


def sales_lines(session: Session, wanted: SalesFilter) -> list[SalesLine]:
    """The sold lines that match everything given, in bill order.

    Salesman and route are the bill's, not the customer's of today.
    """
    query = (
        select(Bill, BillLine, Product)
        .join(BillLine, BillLine.bill_id == Bill.id)
        .join(Product, Product.id == BillLine.product_id)
        .options(joinedload(Product.company))
        .order_by(Bill.bill_date, Bill.financial_year, Bill.number, BillLine.line_no)
    )
    if wanted.company_id is not None:
        query = query.where(Product.company_id == wanted.company_id)
    if wanted.low_margin:
        query = query.where(Product.low_margin)
    for column, value in (
        (BillLine.product_id, wanted.product_id),
        (Product.division_id, wanted.division_id),
        (BillLine.batch_no, wanted.batch_no),
    ):
        if value is not None:
            query = query.where(column == value)
    query = _matching(query.where(Bill.is_cancelled.is_(False)), wanted)
    return [SalesLine(*row) for row in session.execute(query)]


def sales_bills(
    session: Session, wanted: SalesFilter, *, include_cancelled: bool = False
) -> list[Bill]:
    """The bills that match, in bill order. A company or low-margin products
    cannot be asked for: a bill's total cannot be split by product."""
    if (
        wanted.company_id is not None
        or wanted.low_margin
        or wanted.product_id is not None
        or wanted.division_id is not None
        or wanted.batch_no is not None
    ):
        raise InvalidInput("This report cannot be limited to a company or product.")
    query = select(Bill).order_by(Bill.bill_date, Bill.financial_year, Bill.number)
    if not include_cancelled:
        query = query.where(Bill.is_cancelled.is_(False))
    return list(session.scalars(_matching(query, wanted)))


def _matching(query: Select, wanted: SalesFilter) -> Select:
    """The parts of the filter that are about the bill."""
    query = query.where(Bill.bill_date.between(wanted.date_from, wanted.date_to))
    for column, value in (
        (Bill.customer_id, wanted.customer_id),
        (Bill.salesman_id, wanted.salesman_id),
        (Bill.route_id, wanted.route_id),
        (Bill.is_cash, wanted.is_cash),
    ):
        if value is not None:
            query = query.where(column == value)
    return query.execution_options(populate_existing=True)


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


def add_up_bills(bills: Iterable[Bill]) -> BillTotal:
    every = list(bills)
    kept = [bill for bill in every if not bill.is_cancelled]
    cash = sum((bill.net for bill in kept if bill.is_cash), _ZERO)
    credit = sum((bill.net for bill in kept if not bill.is_cash), _ZERO)
    return BillTotal(
        bills=len(kept),
        cancelled=len(every) - len(kept),
        first_number=min((bill.number for bill in every), default=None),
        last_number=max((bill.number for bill in every), default=None),
        cash=cash,
        credit=credit,
        bill_discount=sum((bill.bill_discount for bill in kept), _ZERO),
        net=cash + credit,
    )


def total_by(
    rows: Iterable[_Row],
    key: Callable[[_Row], _Key],
    add: Callable[[Iterable[_Row]], _Total] = add_up,
) -> dict[_Key, _Total]:
    """One total for each value of `key`, in the order first met.

    Lines by company: `total_by(lines, lambda row: row.product.company)`.
    Bills by day: `total_by(bills, lambda bill: bill.bill_date, add_up_bills)`.
    """
    groups: dict[_Key, list[_Row]] = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return {name: add(group) for name, group in groups.items()}
