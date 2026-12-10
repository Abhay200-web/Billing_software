"""WP01-B3: activity log (FR-SEC-01, FR-SEC-05, FR-SEC-06, FR-SEC-07)."""

import datetime as dt
import logging

import pytest
from sqlalchemy import select

from pharmacy.common.errors import (
    AccountInactive,
    AccountLocked,
    LoginFailed,
    NotAllowed,
)
from pharmacy.db.models.security import ActivityLog
from pharmacy.services.security import activity
from pharmacy.services.security.activity import list_activity, log
from pharmacy.services.security.auth import MAX_FAILED_LOGINS, log_off, login
from pharmacy.services.security.users import (
    change_password,
    create_user,
    set_active,
    set_administrator,
    set_screen_access,
    unlock,
)
from tests.core.security.conftest import ADMIN_PASSWORD, USER_PASSWORD


def entries(session) -> list[ActivityLog]:
    return list(session.scalars(select(ActivityLog).order_by(ActivityLog.id)))


def actions(session) -> list[str]:
    return [entry.action for entry in entries(session)]


@pytest.fixture
def cashier(migrated_session, admin):
    return create_user(migrated_session, admin, "cashier", USER_PASSWORD)


# --- the log service ---------------------------------------------------------


def test_entry_records_user_screen_action_and_time(migrated_session, admin):
    log(migrated_session, admin, "billing", "Save bill", "bill 101")
    migrated_session.commit()

    entry = entries(migrated_session)[-1]
    assert (entry.user_id, entry.username) == (admin.id, "admin")
    assert (entry.screen, entry.action, entry.details) == (
        "billing",
        "Save bill",
        "bill 101",
    )
    assert abs(dt.datetime.now() - entry.created_at) < dt.timedelta(minutes=1)


def test_entry_is_undone_with_the_failed_work(migrated_session, admin):
    before = len(entries(migrated_session))
    log(migrated_session, admin, "billing", "Save bill")
    migrated_session.rollback()
    assert len(entries(migrated_session)) == before


def test_entry_without_a_user_keeps_the_typed_name(migrated_session, admin):
    log(migrated_session, None, "login", "Failed login", username="stranger")
    migrated_session.commit()
    entry = entries(migrated_session)[-1]
    assert entry.user_id is None
    assert entry.username == "stranger"


def test_long_text_is_shortened(migrated_session, admin):
    log(migrated_session, admin, "s" * 80, "a" * 80, "d" * 400)
    migrated_session.commit()
    entry = entries(migrated_session)[-1]
    assert (len(entry.screen), len(entry.action), len(entry.details)) == (50, 50, 255)


def test_entry_also_goes_to_the_python_log(migrated_session, admin, caplog):
    with caplog.at_level(logging.INFO, logger="pharmacy.activity"):
        log(migrated_session, admin, "billing", "Save bill", "bill 101")
    assert "admin | billing | Save bill | bill 101" in caplog.text


# --- login wiring ------------------------------------------------------------


def test_successful_login_is_logged(migrated_session, cashier):
    login(migrated_session, "cashier", USER_PASSWORD)
    entry = entries(migrated_session)[-1]
    assert (entry.username, entry.screen, entry.action) == ("cashier", "login", "Login")


def test_wrong_password_is_logged_and_kept(migrated_session, cashier):
    with pytest.raises(LoginFailed):
        login(migrated_session, "cashier", "wrong-password")
    entry = entries(migrated_session)[-1]
    assert (entry.action, entry.details) == (
        "Failed login",
        "wrong password (1 in a row)",
    )


def test_unknown_user_is_logged_with_the_typed_name(migrated_session, admin):
    with pytest.raises(LoginFailed):
        login(migrated_session, " ghost ", "whatever")
    entry = entries(migrated_session)[-1]
    assert (entry.user_id, entry.username, entry.details) == (
        None,
        "ghost",
        "unknown user",
    )


def test_locking_the_account_is_logged(migrated_session, cashier):
    for _ in range(MAX_FAILED_LOGINS - 1):
        with pytest.raises(LoginFailed):
            login(migrated_session, "cashier", "wrong-password")
    with pytest.raises(AccountLocked):
        login(migrated_session, "cashier", "wrong-password")
    with pytest.raises(AccountLocked):
        login(migrated_session, "cashier", USER_PASSWORD)

    assert actions(migrated_session)[-3:] == [
        activity.FAILED_LOGIN,
        activity.ACCOUNT_LOCKED,
        activity.FAILED_LOGIN,
    ]
    assert entries(migrated_session)[-1].details == "account locked"


def test_switched_off_user_attempt_is_logged(migrated_session, admin, cashier):
    set_active(migrated_session, admin, cashier.id, False)
    with pytest.raises(AccountInactive):
        login(migrated_session, "cashier", USER_PASSWORD)
    assert entries(migrated_session)[-1].details == "account switched off"


def test_log_off_is_logged(migrated_session, cashier):
    log_off(migrated_session, cashier)
    entry = entries(migrated_session)[-1]
    assert (entry.username, entry.action) == ("cashier", activity.LOG_OFF)


def test_passwords_never_appear_in_the_log(migrated_session, admin, cashier, caplog):
    with caplog.at_level(logging.INFO):
        with pytest.raises(LoginFailed):
            login(migrated_session, "cashier", "my-secret-typo")
        login(migrated_session, "cashier", USER_PASSWORD)
        change_password(migrated_session, admin, cashier.id, "brand-new-pass")
    stored = " ".join(
        f"{e.username} {e.screen} {e.action} {e.details}"
        for e in entries(migrated_session)
    )
    for secret in ("my-secret-typo", USER_PASSWORD, "brand-new-pass", ADMIN_PASSWORD):
        assert secret not in stored
        assert secret not in caplog.text


# --- user management wiring --------------------------------------------------


def test_first_administrator_is_logged(migrated_session, admin):
    entry = entries(migrated_session)[0]
    assert (entry.user_id, entry.action) == (admin.id, "Create first administrator")


def test_each_user_change_is_logged_with_the_administrator(
    migrated_session, admin, cashier
):
    change_password(migrated_session, admin, cashier.id, "new-pass")
    set_active(migrated_session, admin, cashier.id, False)
    set_active(migrated_session, admin, cashier.id, True)
    set_administrator(migrated_session, admin, cashier.id, True)
    set_administrator(migrated_session, admin, cashier.id, False)
    set_screen_access(
        migrated_session, admin, cashier.id, {"billing": True, "stock": False}
    )
    unlock(migrated_session, admin, cashier.id)

    changes = entries(migrated_session)[1:]  # after "Create first administrator"
    assert [e.action for e in changes] == [
        "Create user",
        "Change password",
        "Switch off",
        "Switch on",
        "Make administrator",
        "Remove administrator",
        "Set screen access",
        "Unlock",
    ]
    assert {e.username for e in changes} == {"admin"}
    assert changes[0].details == "user: cashier (restricted)"
    assert changes[6].details == "user: cashier; billing=yes, stock=no"


def test_refused_action_writes_nothing(migrated_session, admin, cashier):
    before = len(entries(migrated_session))
    with pytest.raises(NotAllowed):
        create_user(migrated_session, cashier, "other", USER_PASSWORD)
    with pytest.raises(NotAllowed):
        set_active(migrated_session, admin, admin.id, False)  # last administrator
    assert len(entries(migrated_session)) == before


# --- viewing and filtering (FR-SEC-06) ---------------------------------------


def add_entry(session, user, action, when, screen="billing"):
    entry = log(session, user, screen, action)
    entry.created_at = when
    session.commit()


def test_list_is_newest_first(migrated_session, admin):
    add_entry(migrated_session, admin, "Old", dt.datetime(2026, 1, 1, 9, 0, 0))
    add_entry(migrated_session, admin, "New", dt.datetime(2026, 1, 2, 9, 0, 0))
    listed = list_activity(migrated_session, admin, screen="billing")
    assert [e.action for e in listed] == ["New", "Old"]


def test_list_filters_by_date_range_including_the_last_day(migrated_session, admin):
    add_entry(migrated_session, admin, "Before", dt.datetime(2026, 3, 31, 23, 59, 59))
    add_entry(migrated_session, admin, "First day", dt.datetime(2026, 4, 1, 0, 0, 0))
    add_entry(migrated_session, admin, "Last day", dt.datetime(2026, 4, 30, 23, 59, 59))
    add_entry(migrated_session, admin, "After", dt.datetime(2026, 5, 1, 0, 0, 0))
    listed = list_activity(
        migrated_session,
        admin,
        date_from=dt.date(2026, 4, 1),
        date_to=dt.date(2026, 4, 30),
    )
    assert [e.action for e in listed] == ["Last day", "First day"]


def test_list_filters_by_user_screen_and_action(migrated_session, admin, cashier):
    add_entry(migrated_session, cashier, "Save bill", dt.datetime(2026, 4, 1, 10, 0, 0))
    add_entry(
        migrated_session, cashier, "Save receipt", dt.datetime(2026, 4, 1, 11, 0, 0)
    )

    by_user = list_activity(migrated_session, admin, user_id=cashier.id)
    assert {e.username for e in by_user} == {"cashier"}
    by_action = list_activity(migrated_session, admin, action="Save receipt")
    assert [e.action for e in by_action] == ["Save receipt"]
    by_screen = list_activity(migrated_session, admin, screen="users")
    assert {e.screen for e in by_screen} == {"users"}


def test_only_an_administrator_can_view_the_log(migrated_session, cashier):
    with pytest.raises(NotAllowed):
        list_activity(migrated_session, cashier)
