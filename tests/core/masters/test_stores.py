"""WP03-B4: stores (FR-MST-07)."""

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.services.masters.stores import (
    create_store,
    delete_store,
    next_store_code,
    search_stores,
    update_store,
)


def listed(session, text: str = "") -> list[tuple[str, str]]:
    session.rollback()  # see only what was really saved
    return [(row.code, row.name) for row in search_stores(session, text)]


def test_create_saves_code_and_name_in_capitals(migrated_session, user):
    create_store(migrated_session, user, " a1 ", " first item ")
    assert listed(migrated_session) == [("A1", "FIRST ITEM")]


def test_code_and_name_are_checked(migrated_session, user):
    for code, name, message in [
        (" ", "Name", "Enter the store code."),
        ("1", " ", "Enter the store name."),
        ("123456", "Name", "at most 5"),
        ("1", "x" * 41, "at most 40"),
    ]:
        with pytest.raises(InvalidInput, match=message):
            create_store(migrated_session, user, code, name)
    assert listed(migrated_session) == []


def test_duplicate_code_is_rejected(migrated_session, user):
    create_store(migrated_session, user, "a1", "First")
    with pytest.raises(InvalidInput, match="That store code is already used."):
        create_store(migrated_session, user, "A1", "Second")
    assert listed(migrated_session) == [("A1", "FIRST")]


def test_next_code(migrated_session, user):
    assert next_store_code(migrated_session) == "1"
    create_store(migrated_session, user, "10", "First")
    assert next_store_code(migrated_session) == "11"


def test_search_by_code_or_name_sorted_by_name(migrated_session, user):
    create_store(migrated_session, user, "1", "Zinc")
    create_store(migrated_session, user, "2", "Aspirin")
    assert listed(migrated_session) == [("2", "ASPIRIN"), ("1", "ZINC")]
    assert listed(migrated_session, "zin") == [("1", "ZINC")]
    assert listed(migrated_session, "2") == [("2", "ASPIRIN")]


def test_update_changes_the_name_only(migrated_session, user):
    row = create_store(migrated_session, user, "1", "First")
    update_store(migrated_session, user, row.id, "Second")
    assert listed(migrated_session) == [("1", "SECOND")]


def test_unused_is_deleted(migrated_session, user):
    row = create_store(migrated_session, user, "1", "First")
    delete_store(migrated_session, user, row.id)
    assert listed(migrated_session) == []


def test_in_use_cannot_be_deleted(
    migrated_session, migrated_engine, user, store_reference
):
    row = create_store(migrated_session, user, "1", "First")
    store_reference(row.id)
    with pytest.raises(NotAllowed, match="This store is used"):
        delete_store(migrated_session, user, row.id)
    assert listed(migrated_session) == [("1", "FIRST")]


def test_unknown_record(migrated_session, user):
    with pytest.raises(NotFound, match="That store was not found."):
        update_store(migrated_session, user, 99, "Name")
    with pytest.raises(NotFound):
        delete_store(migrated_session, user, 99)


def test_every_change_is_logged(migrated_session, user, logged):
    row = create_store(migrated_session, user, "1", "First")
    update_store(migrated_session, user, row.id, "Second")
    delete_store(migrated_session, user, row.id)
    assert logged() == [
        ("cashier", "stores", "Create store", "store: 1 FIRST"),
        ("cashier", "stores", "Update store", "store: 1 SECOND"),
        ("cashier", "stores", "Delete store", "store: 1 SECOND"),
    ]


@pytest.fixture
def store_reference(migrated_engine):
    from sqlalchemy import Column, ForeignKey, Integer, Table, insert

    from pharmacy.db.base import Base

    table = Table(
        "store_reference",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("store_id", ForeignKey("stores.id")),
    )
    table.create(migrated_engine)

    def add(store_id):
        with migrated_engine.begin() as connection:
            connection.execute(insert(table).values(store_id=store_id))

    try:
        yield add
    finally:
        table.drop(migrated_engine)
        Base.metadata.remove(table)


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_log_failure_rolls_back_store_changes(
    migrated_session, user, monkeypatch, operation
):
    from pharmacy.services.masters import _code_name

    row = create_store(migrated_session, user, "1", "Original")
    row_id = row.id

    def fail(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(_code_name.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log failed"):
        if operation == "create":
            create_store(migrated_session, user, "2", "New")
        elif operation == "update":
            update_store(migrated_session, user, row_id, "Changed")
        else:
            delete_store(migrated_session, user, row_id)
    assert listed(migrated_session) == [("1", "ORIGINAL")]


def test_invalid_update_preserves_name_and_log(migrated_session, user, logged):
    row = create_store(migrated_session, user, "1", "Original")
    before = logged()
    with pytest.raises(InvalidInput):
        update_store(migrated_session, user, row.id, " ")
    assert listed(migrated_session) == [("1", "ORIGINAL")]
    assert logged() == before


def test_store_persists_and_database_rejects_duplicate_codes(
    migrated_session, migrated_engine, user
):
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    from pharmacy.db.models.masters import Store

    row = create_store(migrated_session, user, "abc12", "Main Godown")
    with Session(migrated_engine) as other:
        saved = other.get(Store, row.id)
        assert (saved.code, saved.name) == ("ABC12", "MAIN GODOWN")
        other.add(Store(code="ABC12", name="DUPLICATE"))
        with pytest.raises(IntegrityError):
            other.commit()
