"""Stock and sales files for companies (WP15-B3; FR-STK-10, FR-INT-05).

Everything here reads the database and writes only the files. Sales are what
the bills say; cancelled bills are left out. The old program's "area-wise"
upload lists sales customer by customer, so `customer_sales` does too, with
each customer's area and the bill's route beside them.
"""

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Company, Customer, Product, Route
from pharmacy.db.models.purchase import Purchase, PurchaseLine
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.reports.export import Table, write_table
from pharmacy.reports.sales import SalesFilter, SalesLine, sales_lines
from pharmacy.reports.tax import bought_lines
from pharmacy.services.settings import get_path
from pharmacy.services.stock.posting import Reason

_ZERO = Decimal("0.00")


def stock_register(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    company_id: int,
    division_id: int | None = None,
) -> Table:
    """Opening stock, each kind of movement and closing stock of every product.

    The quantities come from the stock history, so every row adds up:
    opening + in - out + other = closing. The value uses today's last
    purchase rate, as the old register did.
    """
    query = select(Product).where(Product.company_id == company_id)
    if division_id is not None:
        query = query.where(Product.division_id == division_id)
    products = list(
        session.scalars(
            query.order_by(Product.name, Product.code).execution_options(
                populate_existing=True
            )
        )
    )
    moved, later = defaultdict(int), defaultdict(int)
    for product_id, reason, day, change in session.execute(
        select(
            Batch.product_id,
            StockMovement.reason,
            StockMovement.moved_on,
            StockMovement.change,
        )
        .join(Batch, Batch.id == StockMovement.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .where(Product.company_id == company_id, StockMovement.moved_on >= date_from)
    ):
        if day > date_to:
            later[product_id] += change
        else:
            moved[product_id, reason] += change

    bought_free = defaultdict(int)
    for row in bought_lines(session, date_from, date_to):
        bought_free[row.line.product_id] += row.line.free_quantity
    sold_free, sales_value = defaultdict(int), defaultdict(Decimal)
    wanted = SalesFilter(date_from, date_to, company_id=company_id)
    for row in sales_lines(session, wanted):
        sold_free[row.product.id] += row.line.free_quantity
        sales_value[row.product.id] += row.line.quantity * row.line.rate

    rows = []
    for product in products:
        net = {reason: moved[product.id, reason] for reason in Reason}
        period = sum(net.values())
        closing = product.stock - later[product.id]
        named = (
            Reason.PURCHASE,
            Reason.PURCHASE_RETURN,
            Reason.SALE,
            Reason.SALES_RETURN,
            Reason.EXCESS,
            Reason.SHORTAGE,
            Reason.DAMAGE,
        )
        rows.append(
            (
                product.code,
                product.name,
                product.packing,
                product.purchase_rate,
                closing - period,
                net[Reason.PURCHASE] - bought_free[product.id],
                bought_free[product.id],
                -net[Reason.PURCHASE_RETURN],
                -net[Reason.SALE] - sold_free[product.id],
                sold_free[product.id],
                sales_value[product.id] + _ZERO,
                net[Reason.SALES_RETURN],
                net[Reason.EXCESS],
                -net[Reason.SHORTAGE],
                -net[Reason.DAMAGE],
                period - sum(net[reason] for reason in named),
                closing,
                closing * product.purchase_rate,
            )
        )
    return Table(
        (
            "Code",
            "Product",
            "Packing",
            "Purchase rate",
            "Opening",
            "Purchase",
            "Purchase free",
            "Purchase return",
            "Sales",
            "Sales free",
            "Sales value",
            "Sales return",
            "Excess",
            "Shortage",
            "Damage",
            "Other",
            "Closing",
            "Closing value",
        ),
        rows,
    )


def customer_sales(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    company_id: int,
    division_id: int | None = None,
) -> Table:
    """A company's sales, customer by customer, with totals. No rows if none."""
    lines = _company_lines(
        session, SalesFilter(date_from, date_to, company_id=company_id), division_id
    )
    customers = {row.id: row for row in session.scalars(select(Customer))}
    routes = dict(session.execute(select(Route.id, Route.name)).all())

    def who(row: SalesLine) -> tuple[str, str]:
        customer = customers.get(row.bill.customer_id)
        return row.bill.customer_name, customer.code if customer else ""

    lines.sort(key=lambda row: (who(row), row.bill.bill_date, row.bill.number))
    groups: dict[tuple[str, str], list[SalesLine]] = defaultdict(list)
    for row in lines:
        groups[who(row)].append(row)

    rows, grand = [], _ZERO
    for (name, code), group in groups.items():
        total = _ZERO
        for row in group:
            customer = customers.get(row.bill.customer_id)
            value = row.line.quantity * row.line.rate
            total += value
            rows.append(
                (
                    code,
                    name,
                    customer.place if customer else "",
                    customer.area if customer else "",
                    routes.get(row.bill.route_id, ""),
                    row.bill.number,
                    row.bill.bill_date,
                    row.product.name,
                    row.line.batch_no,
                    row.line.expiry_date,
                    row.line.rate,
                    row.line.quantity,
                    row.line.free_quantity,
                    value,
                )
            )
        rows.append(_total_row("Customer total", total, 14, label_at=1))
        grand += total
    if rows:
        rows.append(_total_row("Grand total", grand, 14, label_at=1))
    return Table(
        (
            "Customer code",
            "Customer",
            "Place",
            "Area",
            "Route",
            "Bill no",
            "Date",
            "Product",
            "Batch",
            "Expiry",
            "Rate",
            "Quantity",
            "Free",
            "Value",
        ),
        rows,
    )


def company_customer_sales(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    company_id: int,
    customer_id: int,
    division_id: int | None = None,
) -> Table:
    """What one customer bought from one company, with the supplier invoice each
    batch came on. Used to claim from the company. Free goods are not counted.
    """
    lines = _company_lines(
        session,
        SalesFilter(date_from, date_to, company_id=company_id, customer_id=customer_id),
        division_id,
    )
    batch_ids = {row.line.batch_id for row in lines}
    invoices = {
        batch_id: (number, day)
        for batch_id, number, day in session.execute(
            select(
                PurchaseLine.batch_id, Purchase.invoice_number, Purchase.invoice_date
            )
            .join(Purchase, Purchase.id == PurchaseLine.purchase_id)
            .where(
                PurchaseLine.batch_id.in_(batch_ids), Purchase.is_cancelled.is_(False)
            )
        )
    }
    prices = dict(
        session.execute(
            select(Batch.id, Batch.sales_rate).where(Batch.id.in_(batch_ids))
        ).all()
    )
    lines.sort(key=lambda row: (row.product.name, row.product.code, row.bill.number))

    rows, total = [], _ZERO
    for row in lines:
        number, day = invoices.get(row.line.batch_id, ("", None))
        rate = prices[row.line.batch_id]
        value = row.line.quantity * rate
        total += value
        rows.append(
            (
                row.product.name,
                row.bill.number,
                row.line.quantity,
                number,
                day,
                rate,
                value,
            )
        )
    if rows:
        rows.append(_total_row("Total", total, 7, label_at=0))
    return Table(
        (
            "Product",
            "Bill no",
            "Quantity",
            "Invoice no",
            "Invoice date",
            "Rate",
            "Amount",
        ),
        rows,
    )


def write_uploads(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    file_type: str = "xlsx",
) -> list[Path]:
    """Write every company's stock and sales files into the export folder.

    Files go to `upload/<folder>`, where the folder is the company's "FTP
    folder", or else each division's. Companies with neither get none. A
    company with no sales in the dates gets no sales file, and an old one is
    removed so it is not sent again.
    """
    targets: dict[str, tuple[int, int | None]] = {}
    companies = select(Company).order_by(Company.name)
    for company in session.scalars(companies.execution_options(populate_existing=True)):
        if company.ftp_folder:
            found = [(company.ftp_folder, None)]
        else:
            found = [(d.ftp_folder, d.id) for d in company.divisions if d.ftp_folder]
        for folder, division_id in found:
            # Windows folder names ignore capitals.
            key = folder.upper()
            if Path(folder).name != folder or folder in {".", ".."}:
                raise InvalidInput(f"'{folder}' is not a folder name.")
            if key in targets:
                raise InvalidInput(f"The FTP folder '{folder}' is used twice.")
            targets[key] = (company.id, division_id)

    base = get_path(session, "export_folder") / "upload"
    written = []
    for folder, (company_id, division_id) in targets.items():
        stock = stock_register(session, date_from, date_to, company_id, division_id)
        sales = customer_sales(session, date_from, date_to, company_id, division_id)
        for name, table in (("stock", stock), ("sales", sales)):
            path = base / folder / f"{name}.{file_type}"
            if table.rows:
                written.append(write_table(path, table))
            else:
                path.unlink(missing_ok=True)
    return written


def _company_lines(
    session: Session, wanted: SalesFilter, division_id: int | None
) -> list[SalesLine]:
    return [
        row
        for row in sales_lines(session, wanted)
        if division_id is None or row.product.division_id == division_id
    ]


def _total_row(label: str, total: Decimal, width: int, *, label_at: int) -> tuple:
    row: list = [None] * width
    row[label_at], row[-1] = label, total
    return tuple(row)
