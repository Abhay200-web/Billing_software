"""Batches: the lots of each product (WP05-B1, FR-STK-01).

Batch edit, lock and split are WP05-B4. A locked batch cannot be edited or
split until it is unlocked (FR-PUR-10).
"""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.masters import Product
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.masters.products import ProductPrices, set_prices
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post

SCREEN_BATCHES = "batches"
BATCH_NO_LENGTH = 15
LOCK_REASON_LENGTH = 20


def create_batch(
    session: Session,
    product: Product,
    batch_no: str,
    expiry_date: dt.date | None,
    prices: ProductPrices,
    entry_date: dt.date,
) -> Batch:
    """Add a batch with no stock. Purchase entry calls this for every line.

    It does not commit, so the batch is saved or undone with the purchase.
    Stock is added afterwards by stock posting (WP05-B3). Use parse_expiry()
    from pharmacy/common/dates.py to get the expiry date.
    """
    _check_expiry(product, expiry_date)
    batch = Batch(
        product=product,
        batch_no=clean_text(batch_no, "batch number", BATCH_NO_LENGTH, required=True),
        expiry_date=expiry_date,
        entry_date=entry_date,
    )
    set_prices(batch, prices)
    session.add(batch)
    return batch


def batches_for_product(
    session: Session, product_id: int, *, in_stock_only: bool = False
) -> list[Batch]:
    """The product's batches, oldest entry first, with the stock as saved now."""
    query = (
        select(Batch)
        .where(Batch.product_id == product_id)
        .order_by(Batch.entry_date, Batch.id)
        # Another PC may have sold some since this session last read it.
        .execution_options(populate_existing=True)
    )
    if in_stock_only:
        query = query.where(Batch.stock > 0)
    return list(session.scalars(query))


def edit_batch(
    session: Session,
    user: User,
    batch_id: int,
    batch_no: str,
    expiry_date: dt.date | None,
    prices: ProductPrices,
) -> Batch:
    """Correct the batch number, expiry and prices (FR-PUR-10).

    The stock is never changed here: only stock posting changes it.
    """
    with unit_of_work(session):
        batch = _unlocked_batch(session, batch_id)
        _check_expiry(batch.product, expiry_date)
        batch.batch_no = clean_text(
            batch_no, "batch number", BATCH_NO_LENGTH, required=True
        )
        batch.expiry_date = expiry_date
        set_prices(batch, prices)
        _log(session, user, "Edit batch", batch)
        return batch


def lock_batch(session: Session, user: User, batch_id: int, reason: str) -> Batch:
    """Stop a batch being sold, edited or split until it is unlocked."""
    with unit_of_work(session):
        batch = get_or_not_found(session, Batch, batch_id, "batch")
        batch.lock_reason = clean_text(
            reason, "reason for the lock", LOCK_REASON_LENGTH, required=True
        )
        batch.is_locked = True
        _log(session, user, "Lock batch", batch)
        return batch


def unlock_batch(session: Session, user: User, batch_id: int) -> Batch:
    with unit_of_work(session):
        batch = get_or_not_found(session, Batch, batch_id, "batch")
        batch.is_locked = False
        batch.lock_reason = ""
        _log(session, user, "Unlock batch", batch)
        return batch


def split_batch(
    session: Session,
    user: User,
    batch_id: int,
    quantity: int,
    new_batch_no: str,
    split_on: dt.date,
) -> Batch:
    """Move part of a batch's stock into a new batch (FR-PUR-09).

    The new batch keeps the expiry, prices and entry date, so it is sold in
    the same FIFO turn. Both changes go into the stock history.
    """
    with unit_of_work(session):
        batch = _unlocked_batch(session, batch_id)
        if not isinstance(quantity, int) or quantity <= 0:
            raise InvalidInput("Enter a whole quantity of 1 or more.")
        new_batch = create_batch(
            session,
            batch.product,
            new_batch_no,
            batch.expiry_date,
            ProductPrices(batch.mrp, batch.purchase_rate, batch.sales_rate, batch.ptr),
            batch.entry_date,
        )
        movements = [Movement(batch, -quantity), Movement(new_batch, quantity)]
        post(session, movements, Reason.BATCH_SPLIT, f"Batch {batch.id}", split_on)
        _log(
            session,
            user,
            "Split batch",
            batch,
            f", {quantity} to batch id {new_batch.id}",
        )
        return new_batch


def _check_expiry(product: Product, expiry_date: dt.date | None) -> None:
    if expiry_date is None and not product.no_expiry:
        raise InvalidInput(f"Enter the expiry of {product.name}.")


def _unlocked_batch(session: Session, batch_id: int) -> Batch:
    batch = get_or_not_found(session, Batch, batch_id, "batch")
    if batch.is_locked:
        raise NotAllowed(
            f"Batch {batch.batch_no} is locked ({batch.lock_reason}). Unlock it first."
        )
    return batch


def _log(
    session: Session, user: User, action: str, batch: Batch, extra: str = ""
) -> None:
    details = (
        f"product: {batch.product.code}, batch: {batch.batch_no} (id {batch.id}){extra}"
    )
    activity.log(session, user, SCREEN_BATCHES, action, details)
