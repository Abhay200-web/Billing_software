"""WP01-T1: security boundaries, persistence, and failure recovery."""

import pytest
from sqlalchemy import func, select

from pharmacy.common.errors import AccountLocked, InvalidInput, LoginFailed, NotAllowed
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.services.security import activity
from pharmacy.services.security.auth import MAX_FAILED_LOGINS, can_open, login
from pharmacy.services.security.users import (
    create_first_administrator,
    create_user,
    set_active,
    set_screen_access,
)
from tests.core.security.conftest import ADMIN_PASSWORD, USER_PASSWORD


@pytest.fixture
def security_sessions(migrated_engine):
    return make_session_factory(migrated_engine)


@pytest.fixture
def cashier(migrated_session, admin):
    return create_user(
        migrated_session, admin, "cashier", USER_PASSWORD, screens=["billing"]
    )


def lock_account(session, username):
    for _ in range(MAX_FAILED_LOGINS - 1):
        with pytest.raises(LoginFailed):
            login(session, username, "wrong-password")
    with pytest.raises(AccountLocked):
        login(session, username, "wrong-password")


@pytest.mark.parametrize("attempts", [1, MAX_FAILED_LOGINS - 1, MAX_FAILED_LOGINS])
def test_failed_attempts_and_lock_persist_across_sessions(
    cashier, security_sessions, attempts
):
    user_id = cashier.id
    for attempt in range(1, attempts + 1):
        expected = AccountLocked if attempt == MAX_FAILED_LOGINS else LoginFailed
        with security_sessions() as session, pytest.raises(expected):
            login(session, "cashier", "wrong-password")
    with security_sessions() as session:
        stored = session.get(User, user_id)
        assert stored.failed_login_count == attempts
        assert stored.is_locked is (attempts == MAX_FAILED_LOGINS)
        failures = session.scalars(
            select(ActivityLog).where(
                ActivityLog.user_id == user_id,
                ActivityLog.action == activity.FAILED_LOGIN,
            )
        ).all()
        assert len(failures) == attempts
        if stored.is_locked:
            with pytest.raises(AccountLocked):
                login(session, "cashier", USER_PASSWORD)


def test_successful_login_reset_persists_after_reopening_session(
    migrated_session, cashier, security_sessions
):
    for _ in range(MAX_FAILED_LOGINS - 1):
        with pytest.raises(LoginFailed):
            login(migrated_session, "cashier", "wrong-password")
    login(migrated_session, "cashier", USER_PASSWORD)
    with security_sessions() as session:
        stored = session.get(User, cashier.id)
        assert stored.failed_login_count == 0
        assert stored.is_locked is False


@pytest.mark.parametrize("administrator", [False, True])
def test_locked_user_cannot_open_previously_allowed_screen(
    migrated_session, admin, security_sessions, administrator
):
    user = create_user(
        migrated_session,
        admin,
        "operator",
        USER_PASSWORD,
        is_administrator=administrator,
        screens=["billing"],
    )
    assert can_open(migrated_session, user, "billing")
    lock_account(migrated_session, "operator")
    with security_sessions() as session:
        stored = session.get(User, user.id)
        assert stored.is_locked
        assert not can_open(session, stored, "billing")


@pytest.mark.parametrize("state", ["locked", "inactive"])
def test_unavailable_administrator_cannot_manage_users_or_read_activity(
    migrated_session, admin, security_sessions, state
):
    owner = create_user(
        migrated_session, admin, "owner", USER_PASSWORD, is_administrator=True
    )
    if state == "locked":
        lock_account(migrated_session, "owner")
    else:
        set_active(migrated_session, admin, owner.id, False)
    with security_sessions() as session:
        stored = session.get(User, owner.id)
        before = session.scalar(select(func.count()).select_from(ActivityLog))
        with pytest.raises(NotAllowed):
            create_user(session, stored, "unauthorized", USER_PASSWORD)
        with pytest.raises(NotAllowed):
            activity.list_activity(session, stored)
        assert session.scalar(select(func.count()).select_from(ActivityLog)) == before
        assert (
            session.scalar(select(User).where(User.username == "unauthorized")) is None
        )


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("", ADMIN_PASSWORD),
        ("   ", ADMIN_PASSWORD),
        ("x" * 51, ADMIN_PASSWORD),
        ("admin", "12345"),
    ],
)
def test_invalid_first_admin_setup_leaves_no_rows_and_can_be_retried(
    migrated_session, security_sessions, username, password
):
    with pytest.raises(InvalidInput):
        create_first_administrator(migrated_session, username, password)
    with security_sessions() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 0
        assert session.scalar(select(func.count()).select_from(ActivityLog)) == 0
    admin = create_first_administrator(migrated_session, "admin", ADMIN_PASSWORD)
    assert login(migrated_session, "admin", ADMIN_PASSWORD).id == admin.id


def test_first_admin_log_failure_rolls_back_user_and_log_then_allows_retry(
    migrated_session, security_sessions, monkeypatch
):
    original_log = activity.log

    def failing_log(*args, **kwargs):
        original_log(*args, **kwargs)
        raise RuntimeError("simulated activity failure")

    with monkeypatch.context() as patch:
        patch.setattr(activity, "log", failing_log)
        with pytest.raises(RuntimeError, match="simulated activity failure"):
            create_first_administrator(migrated_session, "admin", ADMIN_PASSWORD)
    with security_sessions() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 0
        assert session.scalar(select(func.count()).select_from(ActivityLog)) == 0
    admin = create_first_administrator(migrated_session, "admin", ADMIN_PASSWORD)
    assert admin.is_active and admin.is_administrator
    with security_sessions() as session:
        assert login(session, "admin", ADMIN_PASSWORD).id == admin.id


def test_login_log_failure_rolls_back_password_failure_count_reset(
    migrated_session, cashier, security_sessions, monkeypatch
):
    with pytest.raises(LoginFailed):
        login(migrated_session, "cashier", "wrong-password")
    before = migrated_session.scalar(select(func.count()).select_from(ActivityLog))
    original_log = activity.log

    def failing_log(*args, **kwargs):
        original_log(*args, **kwargs)
        raise RuntimeError("simulated activity failure")

    monkeypatch.setattr(activity, "log", failing_log)
    with pytest.raises(RuntimeError, match="simulated activity failure"):
        login(migrated_session, "cashier", USER_PASSWORD)
    with security_sessions() as session:
        assert session.get(User, cashier.id).failed_login_count == 1
        assert session.scalar(select(func.count()).select_from(ActivityLog)) == before


def test_revoked_screen_permission_is_denied_in_new_session(
    migrated_session, admin, cashier, security_sessions
):
    assert can_open(migrated_session, cashier, "billing")
    set_screen_access(migrated_session, admin, cashier.id, {"billing": False})
    with security_sessions() as session:
        assert not can_open(session, session.get(User, cashier.id), "billing")


def test_deleted_user_reference_cannot_open_screen(migrated_session, cashier):
    migrated_session.delete(cashier)
    migrated_session.commit()
    assert not can_open(migrated_session, cashier, "billing")
