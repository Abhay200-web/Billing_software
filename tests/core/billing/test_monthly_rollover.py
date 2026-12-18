"""WP14-B2: monthly closing using saved bills and actual stock."""

import datetime as dt

import pytest
from alembic import command
from sqlalchemy import func, select

from pharmacy.common.errors import NotAllowed
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.billing.bills import SaleItem, cancel_bill
from pharmacy.services.closing import monthly
from pharmacy.services.stock.posting import Movement, Reason, post
from tests.conftest import alembic_config

DECEMBER_CLOSE = dt.date(2026, 12, 31)
JANUARY_CLOSE = dt.date(2027, 1, 31)


def test_december_rollover_matches_the_worked_example(
    migrated_session, migrated_engine, user, product, add, save, logged
):
    batch = add("A", 120)
    product.opening_stock = 120
    product.last_month_opening_stock = 100
    product.two_months_ago_opening_stock = 80
    product.last_month_sales = 32
    post(
        migrated_session,
        [Movement(batch, 15)],
        Reason.PURCHASE,
        "DEC-PURCHASE",
        dt.date(2026, 12, 15),
    )
    migrated_session.commit()
    save(40, bill_date=DECEMBER_CLOSE)
    assert product.stock == batch.stock == 95
    movement_count = select(func.count()).select_from(StockMovement)
    before = migrated_session.scalar(movement_count)

    monthly.close_month(migrated_session, user, DECEMBER_CLOSE)

    with make_session_factory(migrated_engine)() as reopened:
        stored = reopened.get(Product, product.id)
        assert stored.stock == stored.opening_stock == 95
        assert stored.last_month_opening_stock == 120
        assert stored.two_months_ago_opening_stock == 100
        assert stored.last_month_sales == 40
        assert monthly.last_monthly_close_date(reopened) == DECEMBER_CLOSE
        assert reopened.scalar(movement_count) == before
    assert batch.stock == 95
    assert logged()[-1][2:] == ("Close monthly sales", "2026-12-31")


def test_rollover_counts_paid_units_from_active_bills_in_the_month_only(
    migrated_session, user, product, add, save, hospital
):
    add("A", 100)
    save(4, bill_date=dt.date(2026, 11, 30))
    save(
        bill_date=dt.date(2026, 12, 1),
        items=[SaleItem(product.id, 20, free_quantity=5)],
        is_cash=False,
        customer_id=hospital.id,
    )
    save(3, bill_date=DECEMBER_CLOSE)
    cancelled = save(17, bill_date=DECEMBER_CLOSE)
    cancel_bill(migrated_session, user, cancelled.id)
    save(9, bill_date=dt.date(2027, 1, 1))

    monthly.close_month(migrated_session, user, DECEMBER_CLOSE)
    assert product.last_month_sales == 23

    monthly.close_month(migrated_session, user, JANUARY_CLOSE)
    assert product.last_month_sales == 9


@pytest.mark.parametrize("day", [dt.date(2026, 11, 30), JANUARY_CLOSE])
def test_duplicate_or_earlier_close_cannot_shift_stock_twice(
    migrated_session, user, product, add, logged, day
):
    add("A", 10)
    product.opening_stock = 12
    product.last_month_opening_stock = 15
    migrated_session.commit()
    monthly.close_month(migrated_session, user, JANUARY_CLOSE)
    before = logged()

    with pytest.raises(NotAllowed, match="after the last monthly closing"):
        monthly.close_month(migrated_session, user, day)

    assert monthly.last_monthly_close_date(migrated_session) == JANUARY_CLOSE
    assert product.opening_stock == 10
    assert product.last_month_opening_stock == 12
    assert product.two_months_ago_opening_stock == 15
    assert product.last_month_sales == 0
    assert logged() == before


def test_failed_activity_log_rolls_back_the_rollover_and_date(
    migrated_session, user, product, add, monkeypatch
):
    add("A", 10)
    product.opening_stock = 12
    migrated_session.commit()

    def fail(*args):
        raise RuntimeError("Could not write log")

    with monkeypatch.context() as patch:
        patch.setattr(monthly.activity, "log", fail)
        with pytest.raises(RuntimeError, match="Could not write log"):
            monthly.close_month(migrated_session, user, DECEMBER_CLOSE)

    assert monthly.last_monthly_close_date(migrated_session) is None
    assert product.opening_stock == 12
    monthly.close_month(migrated_session, user, DECEMBER_CLOSE)
    assert product.opening_stock == 10
    assert product.last_month_opening_stock == 12


def test_migration_initializes_rollover_fields_without_changing_existing_stock(
    migrated_session, db_url, user, product, add, save
):
    batch = add("A", 20)
    save(5, bill_date=DECEMBER_CLOSE)
    monthly.close_month(migrated_session, user, DECEMBER_CLOSE)
    product_id, batch_id = product.id, batch.id
    migrated_session.close()

    config = alembic_config(db_url)
    command.downgrade(config, "wp14_drive_backups")
    command.upgrade(config, "head")

    stored = migrated_session.get(Product, product_id)
    assert stored.stock == 15
    assert migrated_session.get(Batch, batch_id).stock == 15
    assert (
        stored.opening_stock,
        stored.last_month_opening_stock,
        stored.two_months_ago_opening_stock,
        stored.last_month_sales,
    ) == (0, 0, 0, 0)
    assert monthly.last_monthly_close_date(migrated_session) is None
