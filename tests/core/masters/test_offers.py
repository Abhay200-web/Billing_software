"""WP04-B4: persisted offers, inclusive lookup, validation and atomic writes."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import Column, ForeignKey, Integer, Table, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.base import Base
from pharmacy.db.models.masters import FreeOffer
from pharmacy.services.masters import offers, products

START = dt.date(2026, 12, 1)
END = dt.date(2026, 12, 31)


@pytest.fixture
def offer_details(product):
    return offers.OfferDetails(product.id, 10, 2, START, END)


def values(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


def test_create_update_search_and_delete(
    migrated_session,
    migrated_engine,
    user,
    product,
    company,
    details,
    offer_details,
    logged,
):
    first = offers.create_offer(migrated_session, user, offer_details)
    first_id = first.id
    with Session(migrated_engine) as reader:
        saved = reader.get(FreeOffer, first_id)
        assert (saved.product_id, saved.qualifying_quantity, saved.free_quantity) == (
            product.id,
            10,
            2,
        )
        assert (saved.starts_on, saved.ends_on, saved.company.id) == (
            START,
            END,
            company.id,
        )
    assert offers.search_offers(migrated_session, " suture ") == [first]
    assert offers.search_offers(migrated_session, product.code) == [first]
    assert offers.search_offers(migrated_session, "%") == []

    other = products.create_product(
        migrated_session, user, company.id, "6", replace(details, name="Another item")
    )
    revised = replace(
        offer_details,
        product_id=other.id,
        qualifying_quantity=5,
        free_quantity=1,
        starts_on=END,
        ends_on=END,
    )
    offers.update_offer(migrated_session, user, first_id, revised)
    with Session(migrated_engine) as reader:
        saved = reader.get(FreeOffer, first_id)
        assert (saved.product_id, saved.qualifying_quantity, saved.free_quantity) == (
            other.id,
            5,
            1,
        )
        assert (saved.starts_on, saved.ends_on) == (END, END)
    assert offers.offers_for_product(migrated_session, product.id, END) == []
    assert offers.offers_for_product(migrated_session, other.id, END) == [first]
    offers.delete_offer(migrated_session, user, first_id)
    with Session(migrated_engine) as reader:
        assert reader.get(FreeOffer, first_id) is None
    actions = [row[2] for row in logged() if row[1] == "offers"]
    assert actions == ["Create offer", "Update offer", "Delete offer"]


@pytest.mark.parametrize(
    "on_date, matches",
    [
        (START - dt.timedelta(days=1), False),
        (START, True),
        (dt.date(2026, 12, 15), True),
        (END, True),
        (END + dt.timedelta(days=1), False),
    ],
)
def test_lookup_includes_both_dates_only(
    migrated_session, user, offer_details, on_date, matches
):
    row = offers.create_offer(migrated_session, user, offer_details)
    assert offers.offers_for_product(
        migrated_session, offer_details.product_id, on_date
    ) == ([row] if matches else [])


def test_lookup_returns_all_overlaps_only_for_requested_product(
    migrated_session, user, product, company, details, offer_details
):
    other = products.create_product(migrated_session, user, company.id, "6", details)
    late = offers.create_offer(
        migrated_session, user, replace(offer_details, starts_on=END)
    )
    early = offers.create_offer(migrated_session, user, offer_details)
    identical = offers.create_offer(migrated_session, user, offer_details)
    offers.create_offer(
        migrated_session, user, replace(offer_details, product_id=other.id)
    )
    assert offers.offers_for_product(migrated_session, product.id, END) == [
        early,
        identical,
        late,
    ]
    assert (
        offers.offers_for_product(migrated_session, other.id, END)[0].product_id
        == other.id
    )


def test_one_day_offer_and_empty_lookup(migrated_session, user, offer_details):
    product_id = offer_details.product_id
    assert offers.offers_for_product(migrated_session, product_id, END) == []
    row = offers.create_offer(
        migrated_session, user, replace(offer_details, starts_on=END)
    )
    assert offers.offers_for_product(migrated_session, product_id, END) == [row]
    assert (
        offers.offers_for_product(
            migrated_session, product_id, END - dt.timedelta(days=1)
        )
        == []
    )
    assert (
        offers.offers_for_product(
            migrated_session, product_id, END + dt.timedelta(days=1)
        )
        == []
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"qualifying_quantity": 0},
        {"qualifying_quantity": -1},
        {"qualifying_quantity": True},
        {"qualifying_quantity": Decimal("1.5")},
        {"qualifying_quantity": "10"},
        {"free_quantity": 0},
        {"free_quantity": -2},
        {"free_quantity": False},
        {"free_quantity": Decimal("1.5")},
        {"starts_on": None},
        {"ends_on": "2026-12-31"},
        {"starts_on": dt.datetime(2026, 12, 1)},
        {"ends_on": START - dt.timedelta(days=1)},
    ],
)
def test_invalid_create_and_update_leave_data_and_logs_unchanged(
    migrated_session, migrated_engine, user, offer_details, changes, logged
):
    row = offers.create_offer(migrated_session, user, offer_details)
    row_id, before, logs = row.id, values(row), logged()
    invalid = replace(offer_details, **changes)
    with pytest.raises(InvalidInput):
        offers.create_offer(migrated_session, user, invalid)
    with pytest.raises(InvalidInput):
        offers.update_offer(migrated_session, user, row_id, invalid)
    with Session(migrated_engine) as reader:
        assert values(reader.get(FreeOffer, row_id)) == before
        assert len(list(reader.scalars(select(FreeOffer)))) == 1
    assert logged() == logs


def test_missing_product_does_not_save_or_update(
    migrated_session, user, offer_details, logged
):
    row = offers.create_offer(migrated_session, user, offer_details)
    row_id, before, logs = row.id, values(row), logged()
    invalid = replace(offer_details, product_id=999999)
    with pytest.raises(NotFound):
        offers.create_offer(migrated_session, user, invalid)
    with pytest.raises(NotFound):
        offers.update_offer(migrated_session, user, row_id, invalid)
    assert values(migrated_session.get(FreeOffer, row_id)) == before
    assert logged() == logs
    with pytest.raises(NotFound):
        offers.offers_for_product(migrated_session, 999999, START)


@pytest.mark.parametrize("operation", ["update", "delete"])
def test_missing_offer(migrated_session, user, offer_details, operation):
    with pytest.raises(NotFound):
        if operation == "update":
            offers.update_offer(migrated_session, user, 999999, offer_details)
        else:
            offers.delete_offer(migrated_session, user, 999999)


@pytest.mark.parametrize("on_date", [None, "2026-12-01", dt.datetime(2026, 12, 1)])
def test_lookup_requires_a_date(migrated_session, product, on_date):
    with pytest.raises(InvalidInput):
        offers.offers_for_product(migrated_session, product.id, on_date)


def test_offer_prevents_product_deletion(
    migrated_session, user, product, offer_details
):
    row = offers.create_offer(migrated_session, user, offer_details)
    with pytest.raises(NotAllowed):
        products.delete_product(migrated_session, user, product.id)
    offers.delete_offer(migrated_session, user, row.id)
    products.delete_product(migrated_session, user, product.id)


def test_referenced_offer_cannot_be_deleted(
    migrated_session, migrated_engine, user, offer_details, logged
):
    row = offers.create_offer(migrated_session, user, offer_details)
    row_id, logs = row.id, logged()
    table = Table(
        "offer_use_stand_in",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("offer_id", ForeignKey("free_offers.id")),
    )
    try:
        table.create(migrated_engine)
        with migrated_engine.begin() as connection:
            connection.execute(insert(table).values(offer_id=row_id))
        with pytest.raises(NotAllowed, match="used by other records"):
            offers.delete_offer(migrated_session, user, row_id)
        assert migrated_session.get(FreeOffer, row_id) is not None
        assert logged() == logs
    finally:
        Base.metadata.remove(table)


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_logging_failure_rolls_back_offer_and_activity(
    migrated_session,
    migrated_engine,
    user,
    offer_details,
    logged,
    monkeypatch,
    operation,
):
    row = offers.create_offer(migrated_session, user, offer_details)
    row_id, before, logs = row.id, values(row), logged()
    real_log = offers.activity.log

    def fail(*args, **kwargs):
        real_log(*args, **kwargs)
        migrated_session.flush()
        raise RuntimeError("Log failure")

    monkeypatch.setattr(offers.activity, "log", fail)
    with pytest.raises(RuntimeError, match="Log failure"):
        if operation == "create":
            offers.create_offer(migrated_session, user, offer_details)
        elif operation == "update":
            offers.update_offer(
                migrated_session, user, row_id, replace(offer_details, free_quantity=3)
            )
        else:
            offers.delete_offer(migrated_session, user, row_id)
    with Session(migrated_engine) as reader:
        assert values(reader.get(FreeOffer, row_id)) == before
        assert len(list(reader.scalars(select(FreeOffer)))) == 1
    assert logged() == logs


@pytest.mark.parametrize(
    "changes",
    [
        {"qualifying_quantity": 0},
        {"free_quantity": 0},
        {"ends_on": START - dt.timedelta(days=1)},
    ],
)
def test_migrated_database_enforces_offer_constraints(
    migrated_session, product, changes
):
    fields = {
        "product_id": product.id,
        "qualifying_quantity": 10,
        "free_quantity": 1,
        "starts_on": START,
        "ends_on": END,
    }
    with pytest.raises(IntegrityError):
        migrated_session.execute(insert(FreeOffer).values(**(fields | changes)))
    migrated_session.rollback()
    assert offers.search_offers(migrated_session) == []
