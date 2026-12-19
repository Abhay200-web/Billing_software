"""Stock posting: the only code that changes stock (WP05-B3, BR-05).

A purchase adds stock, a sale takes it away, and every other document that
moves stock posts here too. Each change is written to the stock history,
which is never edited or deleted.
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import update
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters._common import clean_text

REFERENCE_LENGTH = 20


class Reason(StrEnum):
    """The kind of document that changed the stock. Up to 20 characters."""

    PURCHASE = "Purchase"
    PURCHASE_RETURN = "Purchase return"
    SALE = "Sale"
    SALES_RETURN = "Sales return"
    EXCESS = "Excess"
    SHORTAGE = "Shortage"
    DAMAGE = "Damage"
    COMPANY_RETURN = "Company return"
    VERIFICATION = "Stock verification"
    BATCH_SPLIT = "Batch split"
    OPENING_STOCK = "Opening stock"


@dataclass(frozen=True)
class Movement:
    """One change: 10 adds to the batch, -10 takes from it. Include free items."""

    batch: Batch
    change: int


def post(
    session: Session,
    movements: Iterable[Movement],
    reason: Reason,
    reference: str,
    moved_on: dt.date,
) -> None:
    """Change the batches and product totals, and write the stock history.

    It does not commit. Call it inside the document's unit_of_work, so that
    one refused movement undoes the whole document. To cancel a document, post
    the opposite movements with the same reason and reference.
    """
    reference = clean_text(
        reference, "document number", REFERENCE_LENGTH, required=True
    )
    session.flush()  # a batch created in this unit of work needs its id
    # Stock coming in first, so an edited bill can reuse what it gives back.
    for movement in sorted(movements, key=lambda item: item.change, reverse=True):
        _change_stock(session, movement)
        session.add(
            StockMovement(
                batch=movement.batch,
                change=movement.change,
                reason=reason.value,
                reference=reference,
                moved_on=moved_on,
            )
        )


def _change_stock(session: Session, movement: Movement) -> None:
    batch, change = movement.batch, movement.change
    if not isinstance(change, int) or change == 0:
        raise InvalidInput("Enter a whole quantity, not 0.")
    # The database checks and changes the stock in one step. Another PC may
    # have sold some since this PC read the batch.
    changed = session.execute(
        update(Batch)
        .where(Batch.id == batch.id, Batch.stock + change >= 0)
        .values(stock=Batch.stock + change)
        .execution_options(synchronize_session=False)
    )
    session.refresh(batch, ["stock"])
    if changed.rowcount == 0:
        raise InvalidInput(
            f"Only {batch.stock} left in batch {batch.batch_no} of "
            f"{batch.product.name}, but {-change} are needed."
        )
    session.execute(
        update(Product)
        .where(Product.id == batch.product_id)
        .values(stock=Product.stock + change)
        .execution_options(synchronize_session=False)
    )
    session.refresh(batch.product, ["stock"])
