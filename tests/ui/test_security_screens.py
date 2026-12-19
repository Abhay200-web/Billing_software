"""WP01-F1: login, menu access, user management and the activity log."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from pharmacy.common.errors import NotAllowed
from pharmacy.services.security import users
from pharmacy.ui.common.screens import SCREENS, AppContext, Screen
from pharmacy.ui.main_window import MainWindow
from pharmacy.ui.views.security.activity_log import ActivityLogScreen
from pharmacy.ui.views.security.first_run import FirstAdministratorDialog
from pharmacy.ui.views.security.login import LoginDialog
from pharmacy.ui.views.security.users import AccessDialog, NewUserDialog, UsersScreen

from .conftest import PASSWORD

SAMPLE = (
    Screen("billing", "Billing", "Sales", lambda context: QWidget()),
    Screen("purchase", "Purchase", "Purchases", lambda context: QWidget()),
    *(screen for screen in SCREENS if screen.group == "Security"),
)


def user_named(context, name):
    with context.session_factory() as session:
        return next(
            u for u in users.list_users(session, context.user) if u.username == name
        )


def test_first_administrator_needs_two_matching_passwords(
    qtbot, session_factory, shown
):
    dialog = FirstAdministratorDialog(session_factory)
    qtbot.addWidget(dialog)
    dialog.username.setText("owner")
    dialog.password.setText(PASSWORD)
    dialog.again.setText("something else")
    dialog.submit()
    assert "not the same" in shown[-1]
    with session_factory() as session:
        assert not users.has_users(session)

    dialog.again.setText(PASSWORD)
    dialog.submit()
    with session_factory() as session:
        assert users.has_users(session)


def test_login_by_keyboard_and_wrong_password(qtbot, session_factory, admin, shown):
    dialog = LoginDialog(session_factory)
    qtbot.addWidget(dialog)
    dialog.username.setText("boss")
    dialog.password.setText("wrong-one")
    qtbot.keyClick(dialog.password, Qt.Key.Key_Return)
    assert dialog.user is None
    assert shown[-1] == "Wrong username or password."
    assert dialog.password.text() == ""

    dialog.password.setText(PASSWORD)
    qtbot.keyClick(dialog.password, Qt.Key.Key_Return)
    assert dialog.user.username == "boss"


def test_fifth_wrong_password_locks_and_says_so(qtbot, context, session_factory, shown):
    with session_factory() as session:
        users.create_user(session, context.user, "clerk", PASSWORD)
    dialog = LoginDialog(session_factory)
    qtbot.addWidget(dialog)
    dialog.username.setText("clerk")
    for _ in range(5):
        dialog.password.setText("wrong-one")
        dialog.log_in()
    assert "locked" in shown[-1]


def test_menu_shows_only_what_the_user_may_open(qtbot, context, session_factory):
    window = MainWindow(context, SAMPLE)
    qtbot.addWidget(window)
    assert window.menu_codes() == ["billing", "purchase", "users", "activity_log"]

    with session_factory() as session:
        clerk = users.create_user(
            session, context.user, "clerk", PASSWORD, screens=["billing", "users"]
        )
    restricted = MainWindow(AppContext(session_factory, clerk), SAMPLE)
    qtbot.addWidget(restricted)
    # "users" is for administrators only, even if a row grants it.
    assert restricted.menu_codes() == ["billing"]


def test_closing_and_logging_off_are_recorded(qtbot, context, session_factory):
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.log_off()
    assert window.logged_off
    log = ActivityLogScreen(context)
    qtbot.addWidget(log)
    actions = {log.table.item(row, 3).text() for row in range(log.table.rowCount())}
    assert "Log off" in actions

    log.action.setCurrentIndex(log.action.findData("Log off"))
    log.reload()
    assert log.table.rowCount() == 1


def test_add_user_and_change_screen_access(qtbot, context):
    screen = UsersScreen(context, SAMPLE)
    qtbot.addWidget(screen)
    dialog = NewUserDialog(context, SAMPLE, screen)
    assert list(dialog.screens.boxes) == ["billing", "purchase"]
    dialog.username.setText("clerk")
    dialog.password.setText(PASSWORD)
    dialog.again.setText(PASSWORD)
    dialog.screens.boxes["billing"].setChecked(True)
    dialog.submit()
    screen.reload()
    assert screen.table.rowCount() == 2

    access = AccessDialog(context, user_named(context, "clerk"), SAMPLE, screen)
    access.screens.boxes["billing"].setChecked(False)
    access.screens.boxes["purchase"].setChecked(True)
    access.submit()
    saved = user_named(context, "clerk").access
    assert {row.screen_code for row in saved if row.is_allowed} == {"purchase"}


def test_the_last_administrator_cannot_be_switched_off(qtbot, context, shown):
    screen = UsersScreen(context)
    qtbot.addWidget(screen)
    screen.table.selectRow(0)
    screen.switch()
    assert shown[-1] == users.LAST_ADMINISTRATOR_MESSAGE
    assert user_named(context, "boss").is_active


def test_only_an_administrator_can_list_users(context, session_factory):
    with session_factory() as session:
        clerk = users.create_user(session, context.user, "clerk", PASSWORD)
    with session_factory() as session, pytest.raises(NotAllowed):
        users.list_users(session, clerk)
