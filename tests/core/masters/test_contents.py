"""WP03-B2: contents (FR-MST-05)."""

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.services.masters.contents import (
    create_content,
    delete_content,
    next_content_code,
    search_contents,
    update_content,
)


def listed(session, text: str = "") -> list[tuple[str, str]]:
    session.rollback()  # see only what was really saved
    return [(row.code, row.name) for row in search_contents(session, text)]


def test_create_saves_code_and_name_in_capitals(migrated_session, user):
    create_content(migrated_session, user, " a1 ", " first item ")
    assert listed(migrated_session) == [("A1", "FIRST ITEM")]


def test_code_and_name_are_checked(migrated_session, user):
    for code, name, message in [
        (" ", "Name", "Enter the content code."),
        ("1", " ", "Enter the content name."),
        ("123456", "Name", "at most 5"),
        ("1", "x" * 41, "at most 40"),
    ]:
        with pytest.raises(InvalidInput, match=message):
            create_content(migrated_session, user, code, name)
    assert listed(migrated_session) == []


def test_duplicate_code_is_rejected(migrated_session, user):
    create_content(migrated_session, user, "a1", "First")
    with pytest.raises(InvalidInput, match="That content code is already used."):
        create_content(migrated_session, user, "A1", "Second")
    assert listed(migrated_session) == [("A1", "FIRST")]


def test_next_code(migrated_session, user):
    assert next_content_code(migrated_session) == "1"
    create_content(migrated_session, user, "10", "First")
    assert next_content_code(migrated_session) == "11"


def test_search_by_code_or_name_sorted_by_name(migrated_session, user):
    create_content(migrated_session, user, "1", "Zinc")
    create_content(migrated_session, user, "2", "Aspirin")
    assert listed(migrated_session) == [("2", "ASPIRIN"), ("1", "ZINC")]
    assert listed(migrated_session, "zin") == [("1", "ZINC")]
    assert listed(migrated_session, "2") == [("2", "ASPIRIN")]


def test_update_changes_the_name_only(migrated_session, user):
    row = create_content(migrated_session, user, "1", "First")
    update_content(migrated_session, user, row.id, "Second")
    assert listed(migrated_session) == [("1", "SECOND")]


def test_unused_is_deleted(migrated_session, user):
    row = create_content(migrated_session, user, "1", "First")
    delete_content(migrated_session, user, row.id)
    assert listed(migrated_session) == []


def test_in_use_cannot_be_deleted(migrated_session, user, product_stand_in):
    row = create_content(migrated_session, user, "1", "First")
    product_stand_in(content_id=row.id)
    with pytest.raises(NotAllowed, match="This content is used"):
        delete_content(migrated_session, user, row.id)
    assert listed(migrated_session) == [("1", "FIRST")]


def test_unknown_record(migrated_session, user):
    with pytest.raises(NotFound, match="That content was not found."):
        update_content(migrated_session, user, 99, "Name")
    with pytest.raises(NotFound):
        delete_content(migrated_session, user, 99)


def test_every_change_is_logged(migrated_session, user, logged):
    row = create_content(migrated_session, user, "1", "First")
    update_content(migrated_session, user, row.id, "Second")
    delete_content(migrated_session, user, row.id)
    assert logged() == [
        ("cashier", "contents", "Create content", "content: 1 FIRST"),
        ("cashier", "contents", "Update content", "content: 1 SECOND"),
        ("cashier", "contents", "Delete content", "content: 1 SECOND"),
    ]
