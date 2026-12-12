"""Choose which batches an item is sold from (WP05-B2, BR-01, BR-02).

The oldest entry date is sold first. Locked, expired and empty batches are
never sold. This module only chooses: stock posting (WP05-B3) reduces the
stock when the bill is saved.
"""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch
from pharmacy.services.stock.batches import batches_for_product

DEFAULT_WARNING_DAYS = 90
DEFAULT_URGENT_DAYS = 30


@dataclass(frozen=True)
class BatchSlice:
    """What is taken from one batch. Each slice becomes one bill line."""

    batch: Batch
    quantity: int
    free_quantity: int


@dataclass(frozen=True)
class Allocation:
    slices: list[BatchSlice]
    # True when a batch being sold expires soon: ask "Short expiry continue?".
    short_expiry: bool
    # True when one of them is within the urgent days: give the stronger warning.
    urgent_expiry: bool


def allocate(
    session: Session,
    product: Product,
    quantity: int,
    today: dt.date,
    *,
    free_quantity: int = 0,
    first_batch_id: int | None = None,
    warning_days: int = DEFAULT_WARNING_DAYS,
    urgent_days: int = DEFAULT_URGENT_DAYS,
    already_sold: Mapping[int, int] = MappingProxyType({}),
) -> Allocation:
    """Choose the batches for a sale, or refuse if there is not enough stock.

    As in the legacy program, the paid quantity is filled before the free
    quantity. first_batch_id is the batch the user picked: it is used first,
    and the oldest stock covers the rest. Pass both warning day counts from Settings.

    already_sold is for editing a bill: batch id to the pieces the bill had. Those
    pieces have left the shop, so they can be billed again even if the batch has
    since expired or been locked, but no more than that.
    """
    needed = quantity + free_quantity
    if quantity < 0 or free_quantity < 0 or needed == 0:
        raise InvalidInput("Enter a quantity of 1 or more.")

    batches = []
    limits: dict[int, int] = {}  # batch id to the pieces that may be taken
    for batch in batches_for_product(session, product.id, in_stock_only=True):
        limit = batch.stock
        if not _can_be_sold(batch, today):
            limit = min(limit, already_sold.get(batch.id, 0))
        if limit > 0:
            batches.append(batch)
            limits[batch.id] = limit
    if first_batch_id is not None:
        if all(batch.id != first_batch_id for batch in batches):
            raise InvalidInput(
                "That batch cannot be sold. It is locked, expired or out of stock."
            )
        batches.sort(key=lambda batch: batch.id != first_batch_id)  # others keep order

    available = sum(limits.values())
    if available < needed:
        raise InvalidInput(
            f"Only {available} of {product.name} can be sold, but {needed} are needed."
        )

    slices = []
    for batch in batches:
        paid = min(quantity, limits[batch.id])
        free = min(free_quantity, limits[batch.id] - paid)
        if paid + free == 0:
            break
        slices.append(BatchSlice(batch, paid, free))
        quantity -= paid
        free_quantity -= free

    return Allocation(
        slices,
        short_expiry=_expires_within(slices, today, warning_days),
        urgent_expiry=_expires_within(slices, today, urgent_days),
    )


def _expires_within(slices: list[BatchSlice], today: dt.date, days: int) -> bool:
    warn_before = today + dt.timedelta(days=days)
    return any(
        part.batch.expiry_date is not None and part.batch.expiry_date < warn_before
        for part in slices
    )


def _can_be_sold(batch: Batch, today: dt.date) -> bool:
    """A batch can be sold up to and including its expiry date."""
    expired = batch.expiry_date is not None and batch.expiry_date < today
    return not batch.is_locked and not expired
