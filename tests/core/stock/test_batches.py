"""WP05-B1: batches (FR-STK-01)."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.stock import Batch
from pharmacy.services.masters.products import (
    ProductPrices,
    delete_product,
    update_product,
)
from pharmacy.services.stock.batches import batches_for_product, create_batch

TODAY = dt.date(2026, 12, 11)
EXPIRY = dt.date(2030, 1, 31)
PRICES = ProductPrices(
    mrp=Decimal("822.00"),
    purchase_rate=Decimal("440.10"),
    sales_rate=Decimal("493.20"),
    ptr=Decimal("500.05"),
)


def test_batch_is_saved_with_every_field(migrated_session, product):
    batch = create_batch(migrated_session, product, " ab12 ", EXPIRY, PRICES, TODAY)
    migrated_session.commit()
    migrated_session.expire_all()

    assert batch.product is product
    assert (batch.batch_no, batch.expiry_date) == ("AB12", EXPIRY)
    assert (str(batch.mrp), str(batch.purchase_rate)) == ("822.00", "440.10")
    assert (str(batch.sales_rate), str(batch.ptr)) == ("493.20", "500.05")
    assert (batch.stock, batch.is_locked, batch.lock_reason) == (0, False, "")
    assert batch.entry_date == TODAY


def test_batch_is_undone_with_the_purchase(migrated_session, product):
    create_batch(migrated_session, product, "AB12", EXPIRY, PRICES, TODAY)
    migrated_session.rollback()
    assert batches_for_product(migrated_session, product.id) == []


def test_only_a_no_expiry_product_can_leave_the_expiry_empty(
    migrated_session, user, product, details
):
    with pytest.raises(InvalidInput, match="Enter the expiry of TEST SUTURE."):
        create_batch(migrated_session, product, "AB12", None, PRICES, TODAY)
    update_product(migrated_session, user, product.id, replace(details, no_expiry=True))
    batch = create_batch(migrated_session, product, "AB12", None, PRICES, TODAY)
    assert batch.expiry_date is None


def test_batch_number_and_prices_are_checked(migrated_session, product):
    with pytest.raises(InvalidInput, match="Enter the batch number."):
        create_batch(migrated_session, product, " ", EXPIRY, PRICES, TODAY)
    wrong = replace(PRICES, mrp=Decimal("1.005"))
    with pytest.raises(InvalidInput, match="at most 2 decimals"):
        create_batch(migrated_session, product, "AB12", EXPIRY, wrong, TODAY)
    assert batches_for_product(migrated_session, product.id) == []


def test_same_batch_number_is_kept_separate_and_listed_oldest_first(
    migrated_session, product
):
    newer = create_batch(migrated_session, product, "AB12", EXPIRY, PRICES, TODAY)
    older = create_batch(
        migrated_session, product, "AB12", EXPIRY, PRICES, dt.date(2026, 1, 1)
    )
    newer.stock = 5
    migrated_session.commit()
    assert batches_for_product(migrated_session, product.id) == [older, newer]
    assert batches_for_product(migrated_session, product.id, in_stock_only=True) == [
        newer
    ]


def test_stock_can_never_be_negative(migrated_session, product):
    batch = create_batch(migrated_session, product, "AB12", EXPIRY, PRICES, TODAY)
    batch.stock = -1
    with pytest.raises(IntegrityError, match="stock_not_negative"):
        migrated_session.commit()


def test_product_with_a_batch_cannot_be_deleted(migrated_session, user, product):
    create_batch(migrated_session, product, "AB12", EXPIRY, PRICES, TODAY)
    migrated_session.commit()
    with pytest.raises(NotAllowed, match="This product is used"):
        delete_product(migrated_session, user, product.id)
    assert migrated_session.query(Batch).count() == 1
