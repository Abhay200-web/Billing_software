"""Stock reports (WP12-B1; FR-STK-06).

Quantities come from the stock history, so a report for an earlier day is
right even after later movements: closing stock on a day is the stock now,
less what moved after that day. Cancelled documents are in the history as
opposite rows, so they cancel out. Values use the product's latest purchase
rate, as the old stock register did (the same rule as `reports/uploads.py`).
"""

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Company, Division, Product
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.reports.export import Table
from pharmacy.reports.uploads import stock_register
from pharmacy.services.numbering import financial_year

ZERO = Decimal("0.00")


def _check_days(*days: dt.date) -> None:
    for day in days:
        financial_year(day)


def _products(
    session: Session, company_id: int | None, division_id: int | None
) -> list[Product]:
    query = select(Product)
    if company_id is not None:
        query = query.where(Product.company_id == company_id)
    if division_id is not None:
        query = query.where(Product.division_id == division_id)
    return list(
        session.scalars(
            query.order_by(Product.name, Product.code).execution_options(
                populate_existing=True
            )
        )
    )


def _stock_on(session: Session, day: dt.date) -> dict[int, int]:
    """Each product's stock at the end of `day`, from the stock history."""
    after: dict[int, int] = defaultdict(int)
    for product_id, change in session.execute(
        select(Batch.product_id, StockMovement.change)
        .join(Batch, Batch.id == StockMovement.batch_id)
        .where(StockMovement.moved_on > day)
    ):
        after[product_id] += change
    stocks = {
        pid: qty for pid, qty in session.execute(select(Product.id, Product.stock))
    }
    return {
        product_id: stock - after[product_id] for product_id, stock in stocks.items()
    }


def register_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    company_id: int | None = None,
    division_id: int | None = None,
) -> Table:
    """The stock register of one company, or of all companies, with a total.

    Builds on `stock_register` from WP15-B3. Stock returned to a company shows
    under "Other" there.
    """
    _check_days(date_from, date_to)
    if date_from > date_to:
        raise InvalidInput("The start date must be on or before the end date.")
    if company_id is None:
        ids = list(session.scalars(select(Company.id).order_by(Company.name)))
    else:
        ids = [company_id]
    headers, rows = (), []
    for one in ids:
        table = stock_register(session, date_from, date_to, one, division_id)
        headers = table.headers
        rows.extend(table.rows)
    if not headers:
        headers = stock_register(session, date_from, date_to, 0).headers
    totals = ["Total", "", "", ""]
    for number in range(4, len(headers)):
        start = ZERO if number in (10, 17) else 0
        totals.append(sum((row[number] for row in rows), start))
    return Table(headers, [*rows, tuple(totals)])


def closing_register(
    session: Session,
    day: dt.date,
    *,
    company_id: int | None = None,
    division_id: int | None = None,
) -> Table:
    """Stock at the end of `day` for every product with stock, and its value."""
    _check_days(day)
    stock = _stock_on(session, day)
    rows, quantity, value = [], 0, ZERO
    for product in _products(session, company_id, division_id):
        closing = stock.get(product.id, 0)
        if closing == 0:
            continue
        amount = closing * product.purchase_rate
        rows.append(
            (
                product.code,
                product.name,
                product.packing,
                closing,
                product.purchase_rate,
                amount,
            )
        )
        quantity += closing
        value += amount
    rows.append(("Total", "", "", quantity, "", value))
    return Table(
        ("Code", "Product", "Packing", "Closing", "Purchase rate", "Value"), rows
    )


def stock_ledger(
    session: Session, product_id: int, date_from: dt.date, date_to: dt.date
) -> Table:
    """One product's movements with a running balance, opening to closing."""
    _check_days(date_from, date_to)
    if date_from > date_to:
        raise InvalidInput("The start date must be on or before the end date.")
    product = session.get(Product, product_id)
    if product is None:
        raise InvalidInput("Choose a product.")
    opening = _stock_on(session, date_from - dt.timedelta(days=1))[product.id]
    balance = opening
    rows = [(None, "Opening", "", "", 0, 0, balance)]
    movements = session.execute(
        select(StockMovement, Batch.batch_no)
        .join(Batch, Batch.id == StockMovement.batch_id)
        .where(
            Batch.product_id == product.id,
            StockMovement.moved_on >= date_from,
            StockMovement.moved_on <= date_to,
        )
        .order_by(StockMovement.moved_on, StockMovement.id)
    )
    for movement, batch_no in movements:
        balance += movement.change
        rows.append(
            (
                movement.moved_on,
                movement.reason,
                movement.reference,
                batch_no,
                max(movement.change, 0),
                max(-movement.change, 0),
                balance,
            )
        )
    rows.append((None, "Closing", "", "", 0, 0, balance))
    return Table(("Date", "Reason", "Reference", "Batch", "In", "Out", "Balance"), rows)


def stock_and_sales_status(
    session: Session,
    *,
    company_id: int | None = None,
    division_id: int | None = None,
) -> Table:
    """Each product's stock now beside the figures monthly closing keeps (BR-10).

    ASSUMPTION: the old "stock and sales status" shows the monthly closing
    figures (two months ago, last month, opening, last month's sales) with
    the stock now; see the question in HANDOFF B29.
    """
    rows = []
    for product in _products(session, company_id, division_id):
        rows.append(
            (
                product.code,
                product.name,
                product.packing,
                product.two_months_ago_opening_stock,
                product.last_month_opening_stock,
                product.opening_stock,
                product.last_month_sales,
                product.stock,
            )
        )
    return Table(
        (
            "Code",
            "Product",
            "Packing",
            "Opening two months ago",
            "Opening last month",
            "Opening",
            "Last month sales",
            "Stock now",
        ),
        rows,
    )


def division_valuation(
    session: Session, day: dt.date, *, company_id: int | None = None
) -> Table:
    """Stock value by company and division at the end of `day`, with totals."""
    _check_days(day)
    stock = _stock_on(session, day)
    names = {
        division.id: division.name for division in session.scalars(select(Division))
    }
    totals: dict[tuple[str, str], list] = {}
    for product in _products(session, company_id, None):
        closing = stock.get(product.id, 0)
        if closing == 0:
            continue
        key = (
            product.company.name,
            names.get(product.division_id, "No division"),
        )
        entry = totals.setdefault(key, [0, ZERO])
        entry[0] += closing
        entry[1] += closing * product.purchase_rate
    rows = [
        (company, division, quantity, value)
        for (company, division), (quantity, value) in sorted(totals.items())
    ]
    rows.append(
        (
            "Total",
            "",
            sum(row[2] for row in rows),
            sum((row[3] for row in rows), ZERO),
        )
    )
    return Table(("Company", "Division", "Quantity", "Value"), rows)
