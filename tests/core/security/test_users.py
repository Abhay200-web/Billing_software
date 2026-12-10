"""WP01-B2: user management for administrators (FR-SEC-04, D14)."""

import pytest
from sqlalchemy import func, select

from pharmacy.common.errors import InvalidInput, LoginFailed, NotAllowed, NotFound
from pharmacy.db.models.security import User
from pharmacy.services.security.auth import login
from pharmacy.services.security.users import (
    change_password,
    create_first_administrator,
    create_user,
    set_active,
    set_administrator,
    set_screen_access,
    unlock,
)
from tests.core.security.conftest import USER_PASSWORD


def user_count(session) -> int:
    return session.scalar(select(func.count()).select_from(User))


@pytest.fixture
def cashier(migrated_session, admin):
    return create_user(migrated_session, admin, "cashier", USER_PASSWORD)


def test_first_administrator_is_created_on_an_empty_database(migrated_session):
    admin = create_first_administrator(migrated_session, "admin", "admin-pass")
    assert admin.is_administrator is True
    assert login(migrated_session, "admin", "admin-pass").id == admin.id


def test_first_administrator_cannot_be_created_twice(migrated_session, admin):
    with pytest.raises(NotAllowed):
        create_first_administrator(migrated_session, "second", "admin-pass")
    assert user_count(migrated_session) == 1


def test_administrator_creates_a_restricted_user_with_screens(migrated_session, admin):
    user = create_user(
        migrated_session,
        admin,
        "cashier",
        USER_PASSWORD,
        screens=["billing", "billing"],
    )
    assert user.is_administrator is False
    assert [row.screen_code for row in user.access] == ["billing"]


def test_password_is_stored_hashed(migrated_session, cashier):
    assert USER_PASSWORD not in cashier.password_hash


def test_restricted_user_cannot_manage_users(migrated_session, cashier):
    with pytest.raises(NotAllowed, match="Only an administrator"):
        create_user(migrated_session, cashier, "other", USER_PASSWORD)


def test_switched_off_administrator_cannot_manage_users(migrated_session, admin):
    owner = create_user(
        migrated_session, admin, "owner", "owner-pass", is_administrator=True
    )
    set_active(migrated_session, owner, admin.id, False)
    with pytest.raises(NotAllowed):
        create_user(migrated_session, admin, "other", USER_PASSWORD)


@pytest.mark.parametrize("name", ["cashier", "CASHIER", " Cashier "])
def test_duplicate_username_gets_a_clear_message(
    migrated_session, admin, cashier, name
):
    with pytest.raises(InvalidInput, match="already taken"):
        create_user(migrated_session, admin, name, USER_PASSWORD)
    assert user_count(migrated_session) == 2


@pytest.mark.parametrize(
    ("name", "password", "message"),
    [
        ("", USER_PASSWORD, "Enter a username"),
        ("   ", USER_PASSWORD, "Enter a username"),
        ("x" * 51, USER_PASSWORD, "at most 50 characters"),
        ("cashier", "12345", "at least 6 characters"),
    ],
)
def test_invalid_details_are_refused_and_nothing_is_saved(
    migrated_session, admin, name, password, message
):
    with pytest.raises(InvalidInput, match=message):
        create_user(migrated_session, admin, name, password)
    assert user_count(migrated_session) == 1


def test_username_is_saved_without_surrounding_spaces(migrated_session, admin):
    assert (
        create_user(migrated_session, admin, "  cashier ", USER_PASSWORD).username
        == "cashier"
    )


def test_changed_password_replaces_the_old_one(migrated_session, admin, cashier):
    change_password(migrated_session, admin, cashier.id, "new-pass")
    assert login(migrated_session, "cashier", "new-pass").id == cashier.id
    with pytest.raises(LoginFailed):
        login(migrated_session, "cashier", USER_PASSWORD)


def test_new_password_must_have_6_characters(migrated_session, admin, cashier):
    with pytest.raises(InvalidInput):
        change_password(migrated_session, admin, cashier.id, "short")


def test_last_administrator_cannot_be_switched_off(migrated_session, admin):
    with pytest.raises(NotAllowed, match="active administrator must remain"):
        set_active(migrated_session, admin, admin.id, False)
    migrated_session.refresh(admin)
    assert admin.is_active is True


def test_last_administrator_cannot_lose_the_flag(migrated_session, admin):
    with pytest.raises(NotAllowed, match="active administrator must remain"):
        set_administrator(migrated_session, admin, admin.id, False)


def test_administrator_can_be_switched_off_when_another_remains(
    migrated_session, admin
):
    owner = create_user(
        migrated_session, admin, "owner", "owner-pass", is_administrator=True
    )
    set_active(migrated_session, admin, owner.id, False)
    migrated_session.refresh(owner)
    assert owner.is_active is False


def test_user_can_be_made_administrator(migrated_session, admin, cashier):
    set_administrator(migrated_session, admin, cashier.id, True)
    migrated_session.refresh(cashier)
    assert cashier.is_administrator is True


def test_screen_access_is_replaced(migrated_session, admin, cashier):
    set_screen_access(migrated_session, admin, cashier.id, {"billing": True})
    set_screen_access(
        migrated_session, admin, cashier.id, {"reports": True, "stock": False}
    )
    migrated_session.refresh(cashier)
    assert {row.screen_code: row.is_allowed for row in cashier.access} == {
        "reports": True,
        "stock": False,
    }


def test_unlock_clears_the_lock_and_the_count(migrated_session, admin, cashier):
    cashier.is_locked = True
    cashier.failed_login_count = 5
    migrated_session.commit()

    unlock(migrated_session, admin, cashier.id)
    migrated_session.refresh(cashier)
    assert cashier.is_locked is False
    assert cashier.failed_login_count == 0
    assert login(migrated_session, "cashier", USER_PASSWORD).id == cashier.id


def test_unknown_user_id_is_reported(migrated_session, admin):
    with pytest.raises(NotFound):
        unlock(migrated_session, admin, 999)
