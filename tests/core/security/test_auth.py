"""WP01-B2: login and lockout (FR-SEC-01, D14) and screen access (FR-SEC-02)."""

import pytest

from pharmacy.common.errors import AccountInactive, AccountLocked, LoginFailed
from pharmacy.services.security import passwords
from pharmacy.services.security.auth import MAX_FAILED_LOGINS, can_open, login
from pharmacy.services.security.users import (
    create_user,
    set_active,
    set_screen_access,
)
from tests.core.security.conftest import ADMIN_PASSWORD, USER_PASSWORD


@pytest.fixture
def cashier(migrated_session, admin):
    return create_user(
        migrated_session, admin, "cashier", USER_PASSWORD, screens=["billing"]
    )


def fail_login(session, username, times):
    for _ in range(times):
        with pytest.raises(LoginFailed):
            login(session, username, "wrong-password")


def test_correct_login_returns_the_user(migrated_session, cashier):
    assert login(migrated_session, "cashier", USER_PASSWORD).id == cashier.id


def test_username_ignores_capitals_and_spaces(migrated_session, cashier):
    assert login(migrated_session, "  CASHIER ", USER_PASSWORD).id == cashier.id


def test_wrong_password_is_refused_and_counted(migrated_session, cashier):
    fail_login(migrated_session, "cashier", 1)
    migrated_session.refresh(cashier)
    assert cashier.failed_login_count == 1
    assert cashier.is_locked is False


def test_unknown_user_gets_the_same_message_as_a_wrong_password(
    migrated_session, admin
):
    with pytest.raises(LoginFailed) as error:
        login(migrated_session, "nobody", "whatever")
    assert error.value.message == "Wrong username or password."


def test_inactive_user_is_refused_even_with_the_right_password(
    migrated_session, admin, cashier
):
    set_active(migrated_session, admin, cashier.id, False)
    with pytest.raises(AccountInactive):
        login(migrated_session, "cashier", USER_PASSWORD)


def test_four_wrong_passwords_do_not_lock(migrated_session, cashier):
    fail_login(migrated_session, "cashier", MAX_FAILED_LOGINS - 1)
    assert login(migrated_session, "cashier", USER_PASSWORD).id == cashier.id


def test_fifth_wrong_password_locks_the_account(migrated_session, cashier):
    fail_login(migrated_session, "cashier", MAX_FAILED_LOGINS - 1)
    with pytest.raises(AccountLocked):
        login(migrated_session, "cashier", "wrong-password")
    migrated_session.refresh(cashier)
    assert cashier.is_locked is True
    assert cashier.failed_login_count == MAX_FAILED_LOGINS


def test_locked_user_is_refused_even_with_the_right_password(migrated_session, cashier):
    fail_login(migrated_session, "cashier", MAX_FAILED_LOGINS - 1)
    with pytest.raises(AccountLocked):
        login(migrated_session, "cashier", "wrong-password")
    with pytest.raises(AccountLocked):
        login(migrated_session, "cashier", USER_PASSWORD)


def test_correct_login_resets_the_count(migrated_session, cashier):
    fail_login(migrated_session, "cashier", MAX_FAILED_LOGINS - 1)
    login(migrated_session, "cashier", USER_PASSWORD)
    fail_login(migrated_session, "cashier", MAX_FAILED_LOGINS - 1)  # still not locked
    assert login(migrated_session, "cashier", USER_PASSWORD).failed_login_count == 0


def test_last_administrator_is_never_locked(migrated_session, admin):
    fail_login(migrated_session, "admin", MAX_FAILED_LOGINS + 2)
    migrated_session.refresh(admin)
    assert admin.is_locked is False
    assert login(migrated_session, "admin", ADMIN_PASSWORD).id == admin.id


def test_administrator_is_locked_when_another_administrator_exists(
    migrated_session, admin
):
    create_user(migrated_session, admin, "owner", "owner-pass", is_administrator=True)
    fail_login(migrated_session, "admin", MAX_FAILED_LOGINS - 1)
    with pytest.raises(AccountLocked):
        login(migrated_session, "admin", "wrong-password")


def test_weaker_hash_is_upgraded_at_login(migrated_session, cashier):
    cashier.password_hash = passwords.hash_password(USER_PASSWORD, iterations=10)
    migrated_session.commit()
    login(migrated_session, "cashier", USER_PASSWORD)
    assert not passwords.needs_rehash(cashier.password_hash)
    assert passwords.verify_password(USER_PASSWORD, cashier.password_hash)


def test_administrator_can_open_every_screen(migrated_session, admin):
    assert can_open(migrated_session, admin, "billing")
    assert can_open(migrated_session, admin, "any-screen")


def test_restricted_user_opens_only_allowed_screens(migrated_session, admin, cashier):
    set_screen_access(
        migrated_session, admin, cashier.id, {"billing": True, "reports": False}
    )
    assert can_open(migrated_session, cashier, "billing")
    assert not can_open(migrated_session, cashier, "reports")
    assert not can_open(migrated_session, cashier, "settings")


def test_inactive_user_can_open_nothing(migrated_session, admin, cashier):
    set_active(migrated_session, admin, cashier.id, False)
    assert not can_open(migrated_session, cashier, "billing")
