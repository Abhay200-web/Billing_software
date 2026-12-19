"""WP12-B2: batch, expiry, non-moving, zero-stock and short-item reports."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.batches import (
    batch_details,
    expiry_level,
    expiry_report,
    non_moving,
    productwise_batchwise,
    short_items,
    zero_stock,
)
from pharmacy.reports.export import Table
from pharmacy.services.settings import update_settings
from tests.core.billing import conftest as billing

add, save = billing.add, billing.save
TODAY = billing.TODAY
D = Decimal


def records(table: Table) -> list[dict]:
    return [dict(zip(table.headers, row, strict=True)) for row in table.rows]


def test_batch_details_hide_empty_batches_unless_asked_and_add_up(
    migrated_session, product, add, save
):
    add("OLD", 4, rate="100.00")
    add("NEW", 10, rate="110.00")
    save(4)  # takes the whole OLD batch first
    rows = records(batch_details(migrated_session))
    assert [r["Batch"] for r in rows] == ["NEW", ""]
    assert rows[0]["Stock"] == 10
    assert rows[0]["Value"] == 10 * rows[0]["Purchase rate"]
    assert rows[-1]["Code"] == "Total" and rows[-1]["Stock"] == 10
    everything = records(batch_details(migrated_session, include_empty=True))
    assert [r["Batch"] for r in everything[:-1]] == ["OLD", "NEW"]
    assert records(batch_details(migrated_session, company_id=999))[-1]["Stock"] == 0
    assert len(records(batch_details(migrated_session, product_id=product.id))) == 2


def test_productwise_batchwise_totals_each_product(migrated_session, product, add):
    add("A", 3)
    add("B", 7)
    rows = records(productwise_batchwise(migrated_session))
    assert [r["Batch"] for r in rows[:2]] == ["A", "B"]
    assert rows[2]["Product"] == f"Total {product.name}" and rows[2]["Stock"] == 10
    assert rows[-1]["Code"] == "Total" and rows[-1]["Stock"] == 10
    assert rows[2]["Value"] == rows[-1]["Value"]


@pytest.mark.parametrize(
    ("days_ahead", "level"),
    [
        (-1, "Expired"),
        (0, "Urgent"),
        (29, "Urgent"),
        (30, "Short"),
        (89, "Short"),
        (90, ""),
    ],
)
def test_expiry_levels_follow_the_billing_warning_test(days_ahead, level):
    expiry = TODAY + dt.timedelta(days=days_ahead)
    assert expiry_level(expiry, TODAY, 90, 30) == level
    assert expiry_level(None, TODAY, 90, 30) == ""


def test_expiry_report_lists_levels_soonest_first_and_follows_the_settings(
    migrated_session, user, product, add
):
    add("GONE", 1, expiry=TODAY - dt.timedelta(days=3))
    add("URGENT", 2, expiry=TODAY + dt.timedelta(days=10))
    add("SHORT", 3, expiry=TODAY + dt.timedelta(days=60))
    add("FINE", 4, expiry=TODAY + dt.timedelta(days=400))
    rows = records(expiry_report(migrated_session, TODAY))
    assert [(r["Batch"], r["Level"], r["Days left"]) for r in rows[:-1]] == [
        ("GONE", "Expired", -3),
        ("URGENT", "Urgent", 10),
        ("SHORT", "Short", 60),
    ]
    assert rows[-1]["Stock"] == 6
    kept = records(expiry_report(migrated_session, TODAY, include_expired=False))
    assert [r["Batch"] for r in kept[:-1]] == ["URGENT", "SHORT"]
    update_settings(
        migrated_session,
        user,
        {"expiry_warning_days": 30, "urgent_expiry_days": 15},
    )
    levels = {
        r["Batch"]: r["Level"]
        for r in records(expiry_report(migrated_session, TODAY))[:-1]
    }
    assert levels == {"GONE": "Expired", "URGENT": "Urgent"}
    with pytest.raises(InvalidInput):
        expiry_report(migrated_session, "2026-12-12")  # type: ignore[arg-type]


def test_batches_without_stock_are_not_in_the_expiry_report(
    migrated_session, product, add, save
):
    add("GONE", 2, expiry=TODAY + dt.timedelta(days=5))
    save(2, confirmed=True)
    assert records(expiry_report(migrated_session, TODAY))[0]["Code"] == "Total"


def test_non_moving_lists_stock_not_sold_in_the_period(
    migrated_session, product, add, save
):
    add("A", 10, expiry=TODAY + dt.timedelta(days=200))
    add("B", 5, expiry=TODAY + dt.timedelta(days=100))
    save(3)  # sold on TODAY
    before = records(
        non_moving(migrated_session, dt.date(2026, 1, 1), dt.date(2026, 12, 11))
    )
    assert len(before) == 1
    assert (before[0]["Stock"], before[0]["Last sale"]) == (12, None)
    assert before[0]["Nearest expiry"] == TODAY + dt.timedelta(days=100)
    assert non_moving(migrated_session, TODAY, TODAY).rows == []
    later = records(
        non_moving(
            migrated_session,
            TODAY + dt.timedelta(days=1),
            TODAY + dt.timedelta(days=30),
        )
    )
    assert later[0]["Last sale"] == TODAY
    assert non_moving(migrated_session, TODAY, TODAY, company_id=999).rows == []
    with pytest.raises(InvalidInput, match="start date"):
        non_moving(migrated_session, TODAY, TODAY - dt.timedelta(days=1))


def test_zero_stock_and_short_items(migrated_session, product, add, save):
    assert records(zero_stock(migrated_session))[0]["Stock"] == 0
    add("A", 5)
    assert zero_stock(migrated_session).rows == []
    assert short_items(migrated_session).rows == []  # no reorder level set
    product.reorder_level = 8
    migrated_session.commit()
    (row,) = records(short_items(migrated_session))
    assert (row["Stock"], row["Reorder level"], row["Short by"]) == (5, 8, 3)
    add("B", 5)  # stock 10 is not below 8
    assert short_items(migrated_session).rows == []
    save(10)
    assert len(zero_stock(migrated_session).rows) == 1
