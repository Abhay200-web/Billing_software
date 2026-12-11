"""Batches: the lots of each product (WP05-B1, FR-STK-01)."""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch
from pharmacy.services.masters._common import clean_text
from pharmacy.services.masters.products import ProductPrices, set_prices

BATCH_NO_LENGTH = 15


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
    if expiry_date is None and not product.no_expiry:
        raise InvalidInput(f"Enter the expiry of {product.name}.")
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
