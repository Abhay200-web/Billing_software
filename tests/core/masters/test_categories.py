"""WP03-B2: categories (FR-MST-04)."""

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.services.masters.categories import (
    create_category,
    delete_category,
    next_category_code,
    search_categories,
    update_category,
)


def listed(session, text: str = "") -> list[tuple[str, str]]:
    session.rollback()  # see only what was really saved
    return [(row.code, row.name) for row in search_categories(session, text)]


def test_create_saves_code_and_name_in_capitals(migrated_session, user):
    create_category(migrated_session, user, " a1 ", " first item ")
    assert listed(migrated_session) == [("A1", "FIRST ITEM")]


def test_code_and_name_are_checked(migrated_session, user):
    for code, name, message in [
        (" ", "Name", "Enter the category code."),
        ("1", " ", "Enter the category name."),
        ("123456", "Name", "at most 5"),
        ("1", "x" * 41, "at most 40"),
    ]:
        with pytest.raises(InvalidInput, match=message):
            create_category(migrated_session, user, code, name)
    assert listed(migrated_session) == []


def test_duplicate_code_is_rejected(migrated_session, user):
    create_category(migrated_session, user, "a1", "First")
    with pytest.raises(InvalidInput, match="That category code is already used."):
        create_category(migrated_session, user, "A1", "Second")
    assert listed(migrated_session) == [("A1", "FIRST")]


def test_next_code(migrated_session, user):
    assert next_category_code(migrated_session) == "1"
    create_category(migrated_session, user, "10", "First")
    assert next_category_code(migrated_session) == "11"


def test_search_by_code_or_name_sorted_by_name(migrated_session, user):
    create_category(migrated_session, user, "1", "Zinc")
    create_category(migrated_session, user, "2", "Aspirin")
    assert listed(migrated_session) == [("2", "ASPIRIN"), ("1", "ZINC")]
    assert listed(migrated_session, "zin") == [("1", "ZINC")]
    assert listed(migrated_session, "2") == [("2", "ASPIRIN")]


def test_update_changes_the_name_only(migrated_session, user):
    row = create_category(migrated_session, user, "1", "First")
    update_category(migrated_session, user, row.id, "Second")
    assert listed(migrated_session) == [("1", "SECOND")]


def test_unused_is_deleted(migrated_session, user):
    row = create_category(migrated_session, user, "1", "First")
    delete_category(migrated_session, user, row.id)
    assert listed(migrated_session) == []


def test_in_use_cannot_be_deleted(migrated_session, user, product_stand_in):
    row = create_category(migrated_session, user, "1", "First")
    product_stand_in(category_id=row.id)
    with pytest.raises(NotAllowed, match="This category is used"):
        delete_category(migrated_session, user, row.id)
    assert listed(migrated_session) == [("1", "FIRST")]


def test_unknown_record(migrated_session, user):
    with pytest.raises(NotFound, match="That category was not found."):
        update_category(migrated_session, user, 99, "Name")
    with pytest.raises(NotFound):
        delete_category(migrated_session, user, 99)


def test_every_change_is_logged(migrated_session, user, logged):
    row = create_category(migrated_session, user, "1", "First")
    update_category(migrated_session, user, row.id, "Second")
    delete_category(migrated_session, user, row.id)
    assert logged() == [
        ("cashier", "categories", "Create category", "category: 1 FIRST"),
        ("cashier", "categories", "Update category", "category: 1 SECOND"),
        ("cashier", "categories", "Delete category", "category: 1 SECOND"),
    ]
