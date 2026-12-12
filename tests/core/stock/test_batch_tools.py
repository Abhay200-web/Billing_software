"""WP05-B4: batch edit, lock and split (FR-PUR-09, FR-PUR-10)."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import (
    batches_for_product,
    create_batch,
    edit_batch,
    lock_batch,
    split_batch,
    unlock_batch,
)
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import check_stock

TODAY = dt.date(2026, 12, 12)
EXPIRY = dt.date(2030, 1, 31)
PRICES = ProductPrices(*[Decimal("10.00")] * 4)
NEW_PRICES = ProductPrices(*[Decimal("12.50")] * 4)


@pytest.fixture
def batch(migrated_session, product) -> Batch:
    """A batch with 10 in stock."""
    with unit_of_work(migrated_session):
        row = create_batch(migrated_session, product, "A", EXPIRY, PRICES, TODAY)
        post(migrated_session, [Movement(row, 10)], Reason.PURCHASE, "P1", TODAY)
    return row


def test_edit_corrects_details_but_not_stock(migrated_session, user, batch, logged):
    later = dt.date(2031, 2, 28)
    edit_batch(migrated_session, user, batch.id, "a2", later, NEW_PRICES)

    assert (batch.batch_no, batch.expiry_date, batch.stock) == ("A2", later, 10)
    assert batch.mrp == Decimal("12.50")
    assert logged()[-1][1:3] == ("batches", "Edit batch")


def test_locked_batch_cannot_be_edited_or_split(migrated_session, user, batch):
    lock_batch(migrated_session, user, batch.id, "damaged box")
    with pytest.raises(NotAllowed, match="is locked"):
        edit_batch(migrated_session, user, batch.id, "A", EXPIRY, NEW_PRICES)
    with pytest.raises(NotAllowed, match="is locked"):
        split_batch(migrated_session, user, batch.id, 2, "B", TODAY)

    unlock_batch(migrated_session, user, batch.id)
    split_batch(migrated_session, user, batch.id, 2, "B", TODAY)
    assert (batch.is_locked, batch.lock_reason, batch.stock) == (False, "", 8)


def test_split_moves_stock_into_a_new_batch_with_the_same_details(
    migrated_session, user, product, batch
):
    new = split_batch(migrated_session, user, batch.id, 4, "B", TODAY)

    assert batches_for_product(migrated_session, product.id) == [batch, new]
    assert (batch.stock, new.stock, product.stock) == (6, 4, 10)
    assert (new.expiry_date, new.mrp, new.entry_date) == (EXPIRY, batch.mrp, TODAY)
    assert check_stock(migrated_session) == []


def test_split_of_more_than_the_stock_saves_nothing(
    migrated_session, user, product, batch
):
    with pytest.raises(InvalidInput, match="Only 10 left"):
        split_batch(migrated_session, user, batch.id, 11, "B", TODAY)
    assert batches_for_product(migrated_session, product.id) == [batch]
    assert batch.stock == 10
