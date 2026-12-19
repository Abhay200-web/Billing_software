"""The one list of screens, read by the menu and by screen access (FR-SEC-02).

To add a screen: write its widget under ``ui/views/``, add a ``Screen`` to
``SCREENS`` with a factory that imports it, and use the same ``code`` for the
screen name in the service's activity log. The menu and the access check boxes
then show it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtWidgets import QWidget
from sqlalchemy.orm import Session

from pharmacy.db.models.security import User


@dataclass(frozen=True)
class AppContext:
    """What every screen gets: a way to open a session, and who is logged in."""

    session_factory: Callable[[], Session]
    user: User


@dataclass(frozen=True)
class Screen:
    code: str
    title: str
    group: str
    factory: Callable[[AppContext], QWidget]
    administrator_only: bool = False  # never granted to a restricted user


def _users(context: AppContext) -> QWidget:
    from pharmacy.ui.views.security.users import UsersScreen

    return UsersScreen(context)


def _activity_log(context: AppContext) -> QWidget:
    from pharmacy.ui.views.security.activity_log import ActivityLogScreen

    return ActivityLogScreen(context)


SCREENS: tuple[Screen, ...] = (
    Screen("users", "Users", "Security", _users, administrator_only=True),
    Screen(
        "activity_log",
        "Activity log",
        "Security",
        _activity_log,
        administrator_only=True,
    ),
)
