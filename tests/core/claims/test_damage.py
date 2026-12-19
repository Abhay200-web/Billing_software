"""WP10-B2: the shop's own damage entries (HANDOFF B26)."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import DamageEntry
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.claims import damage
from pharmacy.services.stock.batches import lock_batch
from pharmacy.services.stock.verification import check_stock

D = Decimal
DAY = dt.date(2026, 12, 16)


@pytest.fixture
def request_(stocked_batch):
    return damage.DamageRequest(DAY, [damage.DamageItem(stocked_batch.id, 3)])


def moves(session):
    session.rollback()
    return [
        (m.change, m.reason, m.reference)
        for m in session.scalars(select(StockMovement).order_by(StockMovement.id))
    ]


def test_save_writes_stock_off_with_the_damage_reason_and_no_total(
    migrated_session, user, stocked_batch, request_, logged
):
    saved = damage.save_damage(migrated_session, user, request_, today=DAY)
    assert (saved.financial_year, saved.number) == (2026, 1)
    assert (saved.lines[0].quantity, saved.lines[0].rate) == (3, D(100))
    assert not hasattr(saved, "total")
    assert stocked_batch.stock == stocked_batch.product.stock == 7
    assert moves(migrated_session)[-1] == (-3, "Damage", "2026/1")
    assert [row[2] for row in logged() if row[1] == "damage_entry"] == [
        "Save damage entry"
    ]
    assert check_stock(migrated_session) == []


def test_locked_and_expired_batches_are_allowed_and_rate_can_change(
    migrated_session, user, stocked_batch
):
    lock_batch(migrated_session, user, stocked_batch.id, "Damaged")
    request = damage.DamageRequest(
        DAY, [damage.DamageItem(stocked_batch.id, 10, D("12.50"))]
    )
    saved = damage.save_damage(migrated_session, user, request, today=DAY)
    assert saved.lines[0].rate == D("12.50")
    assert stocked_batch.stock == 0


@pytest.mark.parametrize("quantity", [0, -2, True, 11])
@pytest.mark.parametrize("operation", ["preview", "save"])
def test_bad_or_excess_quantities_are_refused_without_changes(
    migrated_session, user, stocked_batch, quantity, operation
):
    request = damage.DamageRequest(DAY, [damage.DamageItem(stocked_batch.id, quantity)])
    before = moves(migrated_session)
    with pytest.raises(InvalidInput):
        if operation == "preview":
            damage.preview_damage(migrated_session, request, today=DAY)
        else:
            damage.save_damage(migrated_session, user, request, today=DAY)
    assert moves(migrated_session) == before
    assert migrated_session.scalars(select(DamageEntry)).all() == []
    assert migrated_session.scalars(select(Counter)).all() == []


def test_same_batch_twice_cannot_exceed_stock(migrated_session, user, stocked_batch):
    request = damage.DamageRequest(
        DAY,
        [
            damage.DamageItem(stocked_batch.id, 6),
            damage.DamageItem(stocked_batch.id, 5),
        ],
    )
    with pytest.raises(InvalidInput, match="Only 10 left"):
        damage.save_damage(migrated_session, user, request, today=DAY)


def test_empty_entry_and_dates_are_refused(
    migrated_session, user, stocked_batch, request_
):
    with pytest.raises(InvalidInput, match="at least one"):
        damage.save_damage(
            migrated_session, user, replace(request_, items=[]), today=DAY
        )
    with pytest.raises(InvalidInput, match="before the batch entry date"):
        damage.save_damage(
            migrated_session,
            user,
            replace(request_, entry_date=dt.date(2024, 1, 1)),
            today=DAY,
        )
    with pytest.raises(InvalidInput, match="after today"):
        damage.preview_damage(
            migrated_session,
            replace(request_, entry_date=DAY + dt.timedelta(days=1)),
            today=DAY,
        )


def test_cancel_restores_stock_keeps_number_and_blocks_repeat(
    migrated_session, user, stocked_batch, request_, logged
):
    saved = damage.save_damage(migrated_session, user, request_, today=DAY)
    damage.cancel_damage(migrated_session, user, saved.id)
    assert stocked_batch.stock == stocked_batch.product.stock == 10
    kept = damage.damage_for_id(migrated_session, saved.id)
    assert kept.is_cancelled and kept.number == 1
    assert moves(migrated_session)[-2:] == [
        (-3, "Damage", "2026/1"),
        (3, "Damage", "2026/1"),
    ]
    with pytest.raises(NotAllowed, match="already cancelled"):
        damage.cancel_damage(migrated_session, user, saved.id)
    with pytest.raises(NotFound):
        damage.cancel_damage(migrated_session, user, 999)
    assert damage.save_damage(migrated_session, user, request_, today=DAY).number == 2
    assert [row[2] for row in logged() if row[1] == "damage_entry"][:2] == [
        "Save damage entry",
        "Cancel damage entry",
    ]
    assert check_stock(migrated_session) == []


def test_search_and_print_data(migrated_session, user, stocked_batch, request_):
    kept = damage.save_damage(migrated_session, user, request_, today=DAY)
    gone = damage.save_damage(migrated_session, user, request_, today=DAY)
    damage.cancel_damage(migrated_session, user, gone.id)
    assert [e.id for e in damage.search_damage(migrated_session)] == [kept.id]
    assert len(damage.search_damage(migrated_session, include_cancelled=True)) == 2
    assert (
        damage.search_damage(migrated_session, start=DAY + dt.timedelta(days=1)) == []
    )
    copy = damage.damage_print_data(migrated_session, kept.id)
    assert (copy.number, copy.lines[0].quantity, copy.is_cancelled) == (1, 3, False)
    assert damage.damage_print_data(migrated_session, gone.id).is_cancelled


def test_failed_save_leaves_nothing_behind(
    migrated_session, user, stocked_batch, request_, monkeypatch
):
    def boom(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(damage.activity, "log", boom)
    with pytest.raises(RuntimeError):
        damage.save_damage(migrated_session, user, request_, today=DAY)
    migrated_session.rollback()
    assert migrated_session.scalars(select(DamageEntry)).all() == []
    assert migrated_session.scalars(select(Counter)).all() == []
    assert migrated_session.get(Batch, stocked_batch.id).stock == 10
