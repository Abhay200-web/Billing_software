"""WP05-B3: changing stock (BR-05)."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.allocation import allocate
from pharmacy.services.stock.batches import batches_for_product, create_batch
from pharmacy.services.stock.posting import Movement, Reason, post

TODAY = dt.date(2026, 12, 11)


def new_batch(session, product, batch_no) -> Batch:
    prices = ProductPrices(*[Decimal("10.00")] * 4)
    return create_batch(session, product, batch_no, dt.date(2030, 1, 31), prices, TODAY)


@pytest.fixture
def batches(migrated_session, product) -> tuple[Batch, Batch]:
    """Batch A with 8 and batch C with 20, bought on one purchase."""
    with unit_of_work(migrated_session):
        a = new_batch(migrated_session, product, "A")
        c = new_batch(migrated_session, product, "C")
        purchase = [Movement(a, 8), Movement(c, 20)]
        post(migrated_session, purchase, Reason.PURCHASE, "P1", TODAY)
    return a, c


def saved(session, product) -> tuple[list[int], int]:
    """Stock of each batch, and the product total, as saved in the database."""
    session.rollback()
    session.expire_all()
    return [b.stock for b in batches_for_product(session, product.id)], product.stock


def history(session) -> list[tuple[str, int, str, str]]:
    rows = session.scalars(select(StockMovement).order_by(StockMovement.id))
    return [(r.batch.batch_no, r.change, r.reason, r.reference) for r in rows]


def test_purchase_then_sale_changes_batches_total_and_history(
    migrated_session, product, batches
):
    assert saved(migrated_session, product) == ([8, 20], 28)
    sale = allocate(migrated_session, product, 12, TODAY, free_quantity=1)
    with unit_of_work(migrated_session):
        taken = [Movement(s.batch, -s.quantity - s.free_quantity) for s in sale.slices]
        post(migrated_session, taken, Reason.SALE, "101", TODAY)

    assert (batches[0].stock, product.stock) == (0, 15)  # seen without a reload
    assert saved(migrated_session, product) == ([0, 15], 15)
    assert history(migrated_session)[2:] == [
        ("C", -5, "Sale", "101"),
        ("A", -8, "Sale", "101"),
    ]


def test_one_refused_line_undoes_the_whole_document(migrated_session, product, batches):
    a, c = batches
    with pytest.raises(InvalidInput) as error, unit_of_work(migrated_session):
        sale = [Movement(a, -8), Movement(c, -21)]
        post(migrated_session, sale, Reason.SALE, "101", TODAY)
    assert error.value.message == (
        "Only 20 left in batch C of TEST SUTURE, but 21 are needed."
    )
    assert saved(migrated_session, product) == ([8, 20], 28)
    assert len(history(migrated_session)) == 2  # only the purchase


def test_error_after_posting_undoes_the_stock(migrated_session, product, batches):
    with pytest.raises(RuntimeError), unit_of_work(migrated_session):
        sale = [Movement(batches[0], -8)]
        post(migrated_session, sale, Reason.SALE, "101", TODAY)
        raise RuntimeError("saving the bill failed")
    assert saved(migrated_session, product) == ([8, 20], 28)
    assert len(history(migrated_session)) == 2


def test_two_pcs_cannot_sell_the_same_stock(
    migrated_engine, migrated_session, product, batches
):
    sale = allocate(migrated_session, product, 5, TODAY)  # this PC sees 8 in batch A
    with make_session_factory(migrated_engine)() as other_pc, unit_of_work(other_pc):
        other = other_pc.get(Batch, batches[0].id)
        post(other_pc, [Movement(other, -6)], Reason.SALE, "101", TODAY)

    with (
        pytest.raises(InvalidInput, match="Only 2 left in batch A"),
        unit_of_work(migrated_session),
    ):
        taken = [Movement(s.batch, -s.quantity) for s in sale.slices]
        post(migrated_session, taken, Reason.SALE, "102", TODAY)
    assert saved(migrated_session, product) == ([2, 20], 22)


def test_cancelling_adds_the_opposite_row(migrated_session, product, batches):
    for change in (-8, 8):
        with unit_of_work(migrated_session):
            row = [Movement(batches[0], change)]
            post(migrated_session, row, Reason.SALE, "101", TODAY)
    assert saved(migrated_session, product) == ([8, 20], 28)
    assert history(migrated_session)[2:] == [
        ("A", -8, "Sale", "101"),
        ("A", 8, "Sale", "101"),
    ]


def test_an_edited_bill_can_reuse_what_it_gives_back(
    migrated_session, product, batches
):
    with unit_of_work(migrated_session):
        post(migrated_session, [Movement(batches[0], -8)], Reason.SALE, "101", TODAY)
    with unit_of_work(migrated_session):
        edit = [Movement(batches[0], -7), Movement(batches[0], 8)]
        post(migrated_session, edit, Reason.SALE, "101", TODAY)
    assert saved(migrated_session, product) == ([1, 20], 21)


@pytest.mark.parametrize("change", [0, 1.5])
def test_only_whole_quantities_are_posted(migrated_session, product, batches, change):
    with (
        pytest.raises(InvalidInput, match="whole quantity"),
        unit_of_work(migrated_session),
    ):
        row = [Movement(batches[0], change)]
        post(migrated_session, row, Reason.EXCESS, "E1", TODAY)
    assert saved(migrated_session, product) == ([8, 20], 28)
