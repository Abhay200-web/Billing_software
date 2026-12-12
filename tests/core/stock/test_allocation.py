"""WP05-B2: choosing the batches for a sale (BR-01, BR-02)."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.stock import Batch
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.allocation import Allocation, allocate
from pharmacy.services.stock.batches import create_batch

TODAY = dt.date(2026, 12, 11)
FAR = dt.date(2030, 1, 31)
EXPIRED = dt.date(2026, 11, 30)


@pytest.fixture
def add(migrated_session, product):
    """Add a batch that entered the shop in the given month of 2026."""

    def add_batch(batch_no, month, stock, expiry=FAR, *, locked=False) -> Batch:
        product.no_expiry = expiry is None
        batch = create_batch(
            migrated_session,
            product,
            batch_no,
            expiry,
            ProductPrices(*[Decimal("10.00")] * 4),
            dt.date(2026, month, 1),
        )
        batch.stock = stock
        batch.is_locked = locked
        migrated_session.commit()
        return batch

    return add_batch


def taken(allocation: Allocation) -> list[tuple[str, int, int]]:
    return [
        (part.batch.batch_no, part.quantity, part.free_quantity)
        for part in allocation.slices
    ]


def test_oldest_stock_first_then_the_next_batch(migrated_session, product, add):
    add("C", 5, 20)
    add("B", 3, 30, EXPIRED)
    add("A", 1, 8)
    result = allocate(migrated_session, product, 12, TODAY, free_quantity=1)
    assert taken(result) == [("A", 8, 0), ("C", 4, 1)]
    assert result.short_expiry is False


def test_free_quantity_can_be_split_over_batches(migrated_session, product, add):
    add("A", 1, 5)
    add("B", 2, 5)
    result = allocate(migrated_session, product, 4, TODAY, free_quantity=3)
    assert taken(result) == [("A", 4, 1), ("B", 0, 2)]


def test_locked_expired_and_empty_batches_are_skipped(migrated_session, product, add):
    add("LOCKED", 1, 10, locked=True)
    add("EXPIRED", 2, 10, EXPIRED)
    add("EMPTY", 3, 0)
    add("GOOD", 4, 10)
    assert taken(allocate(migrated_session, product, 10, TODAY)) == [("GOOD", 10, 0)]
    with pytest.raises(InvalidInput) as error:
        allocate(migrated_session, product, 12, TODAY)
    assert error.value.message == (
        "Only 10 of TEST SUTURE can be sold, but 12 are needed."
    )


def test_batch_can_be_sold_on_its_expiry_date(migrated_session, product, add):
    add("A", 1, 1, TODAY)
    assert taken(allocate(migrated_session, product, 1, TODAY)) == [("A", 1, 0)]
    with pytest.raises(InvalidInput, match="Only 0 of"):
        allocate(migrated_session, product, 1, TODAY + dt.timedelta(days=1))


def test_batch_without_expiry_is_sold_without_a_warning(migrated_session, product, add):
    add("A", 1, 5, None)
    result = allocate(migrated_session, product, 5, TODAY)
    assert (taken(result), result.short_expiry) == ([("A", 5, 0)], False)


def test_warning_only_when_a_batch_being_sold_expires_soon(
    migrated_session, product, add
):
    add("A", 1, 5)
    add("SOON", 2, 5, TODAY + dt.timedelta(days=89))

    def warns(quantity: int, **options) -> bool:
        return allocate(
            migrated_session, product, quantity, TODAY, **options
        ).short_expiry

    assert warns(5) is False  # SOON has stock, but is not being sold
    assert warns(6) is True
    assert warns(6, warning_days=89) is False


def test_picked_batch_is_used_first_then_the_oldest(migrated_session, product, add):
    add("A", 1, 5)
    add("B", 2, 5)
    picked = add("C", 3, 5)
    result = allocate(migrated_session, product, 7, TODAY, first_batch_id=picked.id)
    assert taken(result) == [("C", 5, 0), ("A", 2, 0)]


def test_picked_batch_must_be_sellable(migrated_session, product, add):
    add("A", 1, 5)
    locked = add("B", 2, 5, locked=True)
    with pytest.raises(InvalidInput, match="That batch cannot be sold"):
        allocate(migrated_session, product, 1, TODAY, first_batch_id=locked.id)


@pytest.mark.parametrize(("quantity", "free"), [(0, 0), (-1, 0), (5, -1)])
def test_quantity_must_be_at_least_one(migrated_session, product, quantity, free):
    with pytest.raises(InvalidInput, match="1 or more"):
        allocate(migrated_session, product, quantity, TODAY, free_quantity=free)


def test_stock_changed_by_another_pc_is_seen(
    migrated_engine, migrated_session, product, add
):
    batch = add("A", 1, 10)
    with make_session_factory(migrated_engine)() as other_pc:
        other_pc.get(Batch, batch.id).stock = 3
        other_pc.commit()
    with pytest.raises(InvalidInput, match="Only 3 of"):
        allocate(migrated_session, product, 5, TODAY)


@pytest.mark.parametrize(("days_left", "urgent"), [(29, True), (30, False)])
def test_stronger_warning_within_30_days(
    migrated_session, product, add, days_left, urgent
):
    add("A", 1, 5, TODAY + dt.timedelta(days=days_left))
    result = allocate(migrated_session, product, 1, TODAY)
    assert (result.short_expiry, result.urgent_expiry) == (True, urgent)


def test_shop_can_change_the_urgent_days(migrated_session, product, add):
    add("A", 1, 5, TODAY + dt.timedelta(days=40))
    assert not allocate(migrated_session, product, 1, TODAY).urgent_expiry
    assert allocate(migrated_session, product, 1, TODAY, urgent_days=45).urgent_expiry
