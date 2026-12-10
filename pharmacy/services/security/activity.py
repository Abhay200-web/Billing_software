"""Activity log: who did what, on which screen, and when (WP01-B3).

FR-SEC-05 and NFR-SEC-03: every key action is logged. FR-SEC-06: administrators
view and filter the log. Every service that saves or cancels a business
document calls ``log`` inside its own unit of work (CLAUDE.md rule 10).
"""

import datetime as dt
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.security import ActivityLog, User
from pharmacy.services.security.permissions import require_administrator

logger = logging.getLogger("pharmacy.activity")

# Screens and actions used by the security services. Other services may pass
# their own short names, for example screen "billing", action "Save bill".
SCREEN_LOGIN = "login"
SCREEN_USERS = "users"

LOGIN = "Login"
FAILED_LOGIN = "Failed login"
ACCOUNT_LOCKED = "Account locked"
LOG_OFF = "Log off"
CREATE_FIRST_ADMINISTRATOR = "Create first administrator"
CREATE_USER = "Create user"
CHANGE_PASSWORD = "Change password"
SWITCH_ON = "Switch on"
SWITCH_OFF = "Switch off"
MAKE_ADMINISTRATOR = "Make administrator"
REMOVE_ADMINISTRATOR = "Remove administrator"
SET_SCREEN_ACCESS = "Set screen access"
UNLOCK = "Unlock"

_NAME_LENGTH = 50
_DETAILS_LENGTH = 255


def log(
    session: Session,
    user: User | None,
    screen: str,
    action: str,
    details: str = "",
    *,
    username: str = "",
) -> ActivityLog:
    """Add an entry to the caller's unit of work. It does not commit.

    The entry is saved when the caller commits, and undone with the caller's
    work if that fails. Pass ``user=None`` and ``username`` for a failed login
    with an unknown name. Never pass a password.
    """
    if user is not None and user.id is None:
        session.flush()  # a user created in this unit of work needs its id
    entry = ActivityLog(
        user_id=None if user is None else user.id,
        username=_fit(user.username if user is not None else username, _NAME_LENGTH),
        screen=_fit(screen, _NAME_LENGTH),
        action=_fit(action, _NAME_LENGTH),
        details=_fit(details, _DETAILS_LENGTH),
    )
    session.add(entry)
    logger.info(
        "%s | %s | %s | %s", entry.username or "-", entry.screen, entry.action, details
    )
    return entry


def list_activity(
    session: Session,
    acting_user: User,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    user_id: int | None = None,
    screen: str | None = None,
    action: str | None = None,
) -> list[ActivityLog]:
    """Return log entries, newest first. Administrators only (FR-SEC-06).

    Dates are inclusive: date_to includes the whole of that day.
    """
    require_administrator(session, acting_user)
    query = select(ActivityLog)
    if date_from is not None:
        query = query.where(
            ActivityLog.created_at >= dt.datetime.combine(date_from, dt.time.min)
        )
    if date_to is not None:
        next_day = dt.datetime.combine(date_to + dt.timedelta(days=1), dt.time.min)
        query = query.where(ActivityLog.created_at < next_day)
    if user_id is not None:
        query = query.where(ActivityLog.user_id == user_id)
    if screen is not None:
        query = query.where(ActivityLog.screen == screen)
    if action is not None:
        query = query.where(ActivityLog.action == action)
    query = query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
    return list(session.scalars(query))


def _fit(text: str, length: int) -> str:
    return text[:length]
