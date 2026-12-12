"""WP05-B4: stock count and stock check (FR-STK-03)."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import NotAllowed
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import (
    BatchCount,
    StockMismatch,
    check_stock,
    count_stock,
)

TODAY = dt.date(2026, 12, 12)


@pytest.fixture
def batches(migrated_session, product) -> list[Batch]:
    """Batch A with 8 and batch C with 20."""
    prices = ProductPrices(*[Decimal("10.00")] * 4)
    with unit_of_work(migrated_session):
        rows = [
            create_batch(
                migrated_session, product, no, dt.date(2030, 1, 31), prices, TODAY
            )
            for no in ("A", "C")
        ]
        bought = [Movement(rows[0], 8), Movement(rows[1], 20)]
        post(migrated_session, bought, Reason.PURCHASE, "P1", TODAY)
    return rows


def test_count_posts_only_the_differences(migrated_session, user, product, batches):
    a, c = batches
    counts = [BatchCount(a.id, 8, 6), BatchCount(c.id, 20, 20)]
    assert count_stock(migrated_session, user, counts, TODAY) == 1

    assert (a.stock, c.stock, product.stock) == (6, 20, 26)
    last = migrated_session.scalars(
        select(StockMovement).order_by(StockMovement.id.desc())
    ).first()
    assert (last.change, last.reason) == (-2, "Stock verification")


@pytest.mark.parametrize("counted", [8, 7])
def test_count_is_refused_if_stock_changed_after_the_list_was_opened(
    migrated_session, user, batches, counted
):
    a = batches[0]
    with unit_of_work(migrated_session):
        post(migrated_session, [Movement(a, -3)], Reason.SALE, "101", TODAY)

    with pytest.raises(NotAllowed, match="changed after the count list"):
        count_stock(migrated_session, user, [BatchCount(a.id, 8, counted)], TODAY)
    migrated_session.refresh(a)
    assert a.stock == 5


def test_stock_check_reports_stock_that_does_not_match_history(
    migrated_session, product, batches
):
    assert check_stock(migrated_session) == []
    batches[0].stock = 9  # a change that skipped stock posting
    migrated_session.commit()

    assert check_stock(migrated_session) == [
        StockMismatch(product.code, "A", 9, 8),
        StockMismatch(product.code, "", 28, 29),
    ]
