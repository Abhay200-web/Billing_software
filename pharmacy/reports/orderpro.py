"""The three files the OrderPro handheld app reads (WP15-B4; FR-SYS-02, FR-INT-06).

The layout is the old program's: no heading line, commas, no quotes.

PendingBills.CSV: bill number, amount still owed, bill date (12-Dec-2026),
    age of the bill in days, customer code.
CustomerDatas.CSV: customer code, name and place.
ProductDatas.CSV: product code, name and packing, stock, latest sales rate,
    today's free offer as bought-free (10-1), empty when there is none.
"""

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Customer, Product
from pharmacy.services.masters.customers import search_customers
from pharmacy.services.masters.offers import search_offers
from pharmacy.services.receipts.receipts import owing_bills
from pharmacy.services.settings import get_path

SMALLEST_DUE = Decimal(5)  # a bill owing Rs 5 or less is not sent


def write_orderpro_files(session: Session, today: dt.date) -> list[Path]:
    """Replace the files in the OrderPro folder chosen in Settings."""
    bills = []
    for bill in owing_bills(session):
        due = bill.net - bill.amount_received
        if due > SMALLEST_DUE:
            customer = session.get(Customer, bill.customer_id)
            bills.append(
                (
                    str(bill.number),
                    f"{due:.2f}",
                    f"{bill.bill_date:%d-%b-%Y}",
                    str(abs((today - bill.bill_date).days)),
                    customer.code,
                )
            )
    customers = [
        (row.code, f"{row.name} {row.place}".strip())
        for row in search_customers(session)
    ]
    offers: dict[int, list[str]] = {}
    for offer in search_offers(session):
        if offer.starts_on <= today <= offer.ends_on:
            text = f"{offer.qualifying_quantity}-{offer.free_quantity}"
            offers.setdefault(offer.product_id, []).append(text)
    query = select(Product).order_by(Product.name, Product.code)
    products = [
        (
            row.code,
            f"{row.name} {row.packing}".strip(),
            str(row.stock),
            f"{row.sales_rate:.2f}",
            " ".join(offers.get(row.id, [])),
        )
        for row in session.scalars(query.execution_options(populate_existing=True))
    ]
    folder = get_path(session, "orderpro_folder")
    return [
        _write(folder / "PendingBills.CSV", bills),
        _write(folder / "CustomerDatas.CSV", customers),
        _write(folder / "ProductDatas.CSV", products),
    ]


def _write(path: Path, rows: Iterable[tuple[str, ...]]) -> Path:
    # The app splits each line at the commas and knows no quotes, so a comma
    # inside a name is written as a space.
    lines = [
        ",".join(" ".join(value.replace(",", " ").split()) for value in row) + "\n"
        for row in rows
    ]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # The old program wrote Windows text.
        path.write_text(
            "".join(lines), encoding="cp1252", errors="replace", newline="\r\n"
        )
    except OSError as error:
        raise InvalidInput(f"Could not write {path}.") from error
    return path
