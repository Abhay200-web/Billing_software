"""WP03-B2: helpers shared by every master service."""

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.security import User, UserAccess
from pharmacy.services.masters._common import (
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity


def test_text_is_trimmed_and_saved_in_capitals():
    assert clean_text("  Sun Pharma ", "company name", 50) == "SUN PHARMA"


def test_capitals_can_be_switched_off():
    assert clean_text(" Ab1 ", "account code", 8, capitals=False) == "Ab1"


def test_required_text_cannot_be_blank():
    with pytest.raises(InvalidInput, match="Enter the company name."):
        clean_text("   ", "company name", 50, required=True)


def test_optional_text_can_be_blank():
    assert clean_text("  ", "place", 50) == ""


def test_text_length_is_checked_after_trimming():
    assert clean_text(" abcde ", "code", 5) == "ABCDE"
    with pytest.raises(InvalidInput, match="at most 5 characters"):
        clean_text("abcdef", "code", 5)


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        ([], "001"),
        (["001", "002"], "003"),
        (["001", "009"], "010"),  # a gap is left alone
        (["9", "10"], "011"),  # compared as numbers, not as text
        (["ABC", "004"], "005"),
        (["001", "003", "999"], "002"),  # the top is used: first free number
    ],
)
def test_next_code(codes, expected):
    assert next_code(codes, highest=999, width=3) == expected


def test_next_code_when_every_number_is_used():
    with pytest.raises(NotAllowed, match="up to 3"):
        next_code(["1", "2", "3"], highest=3)


def test_missing_record_gives_a_plain_message(migrated_session):
    with pytest.raises(NotFound, match="That user was not found."):
        get_or_not_found(migrated_session, User, 99, "user")


def test_record_used_by_another_table_is_refused(migrated_session, user):
    activity.log(migrated_session, user, "test", "Test")
    with pytest.raises(NotAllowed, match="In use."):
        ensure_unused(migrated_session, user, "In use.")


def test_rows_owned_by_the_record_do_not_count_as_use(migrated_session, user):
    user.access = [UserAccess(screen_code="billing")]
    migrated_session.flush()
    ensure_unused(migrated_session, user, "In use.")
