"""Login, lockout, and screen access checks (FR-SEC-01, FR-SEC-02, D14).

Lockout (decision D14): 5 wrong passwords in a row lock the account until an
administrator unlocks it. A correct login resets the count. The last
available administrator is never locked, so the shop cannot lose all access.
Every login, failed login, lock and log-off is written to the activity log.
Passwords are never logged.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import (
    AccountInactive,
    AccountLocked,
    BusinessError,
    LoginFailed,
)
from pharmacy.db.models.security import User, UserAccess
from pharmacy.services.security import activity, passwords
from pharmacy.services.security.activity import FAILED_LOGIN, SCREEN_LOGIN
from pharmacy.services.security.users import find_user, other_available_administrators

MAX_FAILED_LOGINS = 5


def login(session: Session, username: str, password: str) -> User:
    """Return the user when the login is allowed; raise a BusinessError if not.

    Every attempt is written to the activity log (FR-SEC-01). The failed-login
    count, the lock and the log entry are saved even when the login fails.
    """
    try:
        user = find_user(session, username)
        error = _check_login(session, user, username, password)
        session.commit()
    except Exception:
        session.rollback()
        raise
    if error is not None:
        raise error
    return user


def log_off(session: Session, user: User) -> None:
    """Record that the user logged off (FR-SEC-07)."""
    try:
        activity.log(session, user, SCREEN_LOGIN, activity.LOG_OFF)
        session.commit()
    except Exception:
        session.rollback()
        raise


def can_open(session: Session, user: User, screen_code: str) -> bool:
    """True when the user may open the screen (FR-SEC-02)."""
    current = session.get(User, user.id)
    if current is None or not current.is_active or current.is_locked:
        return False
    if current.is_administrator:
        return True
    allowed = session.scalar(
        select(UserAccess.is_allowed).where(
            UserAccess.user_id == current.id, UserAccess.screen_code == screen_code
        )
    )
    return bool(allowed)


def _check_login(
    session: Session, user: User | None, username: str, password: str
) -> BusinessError | None:
    """Check one attempt, update the user, add the log entries, return any error."""
    if user is None:
        # Do the same work as a real check, so the time taken does not
        # show which usernames exist.
        passwords.verify_password(password, _dummy_hash())
        activity.log(
            session,
            None,
            SCREEN_LOGIN,
            FAILED_LOGIN,
            "unknown user",
            username=username.strip(),
        )
        return LoginFailed()
    if user.is_locked:
        activity.log(session, user, SCREEN_LOGIN, FAILED_LOGIN, "account locked")
        return AccountLocked()
    if not user.is_active:
        activity.log(session, user, SCREEN_LOGIN, FAILED_LOGIN, "account switched off")
        return AccountInactive()
    if not passwords.verify_password(password, user.password_hash):
        return _record_failed_login(session, user)
    user.failed_login_count = 0
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)
    activity.log(session, user, SCREEN_LOGIN, activity.LOGIN)
    return None


def _record_failed_login(session: Session, user: User) -> LoginFailed | AccountLocked:
    """Count the wrong password, lock if needed (D14), and return the error."""
    user.failed_login_count += 1
    attempt = f"wrong password ({user.failed_login_count} in a row)"
    activity.log(session, user, SCREEN_LOGIN, FAILED_LOGIN, attempt)
    lock = user.failed_login_count >= MAX_FAILED_LOGINS and not (
        user.is_administrator and not other_available_administrators(session, user)
    )
    if lock:
        user.is_locked = True
        activity.log(session, user, SCREEN_LOGIN, activity.ACCOUNT_LOCKED)
        return AccountLocked()
    return LoginFailed()


_dummy_hashes: dict[int, str] = {}


def _dummy_hash() -> str:
    rounds = passwords.ITERATIONS
    if rounds not in _dummy_hashes:
        _dummy_hashes[rounds] = passwords.hash_password("not a real password")
    return _dummy_hashes[rounds]
