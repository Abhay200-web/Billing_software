"""Stock verification: physical count and stock check (WP05-B4, FR-STK-03).

A count corrects the stock straight away, with the reason "Stock
verification". Shortage and excess entries (WP08-B5) are separate documents.
Comparing with last year's data file is not built: it needs the year-end
files of WP14-B3.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.masters import Product
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post

SCREEN_VERIFICATION = "stock verification"
STOCK_CHANGED = (
    "The stock of batch {batch_no} of {name} changed after the count list was "
    "opened. Open the list again and recount it."
)


@dataclass(frozen=True)
class CountLine:
    """One batch to count on the shelf, with the stock saved now."""

    batch_id: int
    product_code: str
    product_name: str
    batch_no: str
    expiry_date: dt.date | None
    stock: int


@dataclass(frozen=True)
class BatchCount:
    """One line of the count list: the stock shown when it was opened, and
    the stock found on the shelf."""

    batch_id: int
    shown: int
    counted: int


@dataclass(frozen=True)
class StockMismatch:
    """A batch or product whose saved stock does not match its history."""

    product_code: str
    batch_no: str  # empty for a product total
    saved: int
    expected: int


def count_lines(
    session: Session, company_id: int, *, include_empty: bool = False
) -> list[CountLine]:
    """A company's batches to count, by product name, oldest entry first.

    ``include_empty`` adds batches with no saved stock, for goods found on the
    shelf.
    """
    query = (
        select(Batch, Product)
        .join(Product, Batch.product_id == Product.id)
        .where(Product.company_id == company_id)
        .order_by(Product.name, Product.code, Batch.entry_date, Batch.id)
        .execution_options(populate_existing=True)
    )
    if not include_empty:
        query = query.where(Batch.stock > 0)
    return [
        CountLine(
            batch.id,
            product.code,
            product.name,
            batch.batch_no,
            batch.expiry_date,
            batch.stock,
        )
        for batch, product in session.execute(query)
    ]


def count_stock(
    session: Session, user: User, counts: Iterable[BatchCount], counted_on: dt.date
) -> int:
    """Post the difference of each counted batch. Returns how many changed.

    The whole count is refused if any batch's stock changed after the count
    list was opened, because the shelf count would then be wrong.
    """
    counts = list(counts)
    if len({count.batch_id for count in counts}) != len(counts):
        raise InvalidInput("A batch is on the count list twice.")
    with unit_of_work(session):
        batches = [
            get_or_not_found(session, Batch, c.batch_id, "batch") for c in counts
        ]
        for count in counts:
            if not isinstance(count.counted, int) or count.counted < 0:
                raise InvalidInput("Enter a counted stock of 0 or more.")
        _ensure_stock(session, batches, [count.shown for count in counts])
        movements = [
            Movement(batch, count.counted - count.shown)
            for batch, count in zip(batches, counts, strict=True)
            if count.counted != count.shown
        ]
        if movements:
            post(
                session,
                movements,
                Reason.VERIFICATION,
                f"Count {counted_on}",
                counted_on,
            )
        # Checked again after posting: the database is now held by this count,
        # so no other PC can change the stock between this check and the commit.
        _ensure_stock(session, batches, [count.counted for count in counts])
        details = f"{len(movements)} of {len(counts)} batches changed, {counted_on}"
        activity.log(session, user, SCREEN_VERIFICATION, "Count stock", details)
        return len(movements)


def _ensure_stock(session: Session, batches: list[Batch], expected: list[int]) -> None:
    for batch, stock in zip(batches, expected, strict=True):
        session.refresh(batch, ["stock"])
        if batch.stock != stock:
            raise NotAllowed(
                STOCK_CHANGED.format(batch_no=batch.batch_no, name=batch.product.name)
            )


def check_stock(session: Session) -> list[StockMismatch]:
    """Check that each batch's stock equals its history, and each product's
    total equals its batches. An empty list means all is correct."""
    history: dict[int, int] = defaultdict(int)
    for batch_id, change in session.execute(
        select(StockMovement.batch_id, StockMovement.change)
    ):
        history[batch_id] += change
    batch_totals: dict[int, int] = defaultdict(int)
    mismatches = []
    for batch in session.scalars(
        select(Batch).order_by(Batch.id).execution_options(populate_existing=True)
    ):
        batch_totals[batch.product_id] += batch.stock
        if batch.stock != history[batch.id]:
            mismatches.append(
                StockMismatch(
                    batch.product.code, batch.batch_no, batch.stock, history[batch.id]
                )
            )
    for product in session.scalars(
        select(Product).order_by(Product.code).execution_options(populate_existing=True)
    ):
        if product.stock != batch_totals[product.id]:
            mismatches.append(
                StockMismatch(product.code, "", product.stock, batch_totals[product.id])
            )
    return mismatches
