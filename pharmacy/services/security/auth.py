"""Login, lockout, and screen access checks (FR-SEC-01, FR-SEC-02, D14).

Lockout (decision D14): 5 wrong passwords in a row lock the account until an
administrator unlocks it. A correct login resets the count. The last
available administrator is never locked, so the shop cannot lose all access.
Writing login attempts to the activity log comes with WP01-B3.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import AccountInactive, AccountLocked, LoginFailed
from pharmacy.db.models.security import User, UserAccess
from pharmacy.services.security import passwords
from pharmacy.services.security.users import find_user, other_available_administrators

MAX_FAILED_LOGINS = 5


def login(session: Session, username: str, password: str) -> User:
    """Return the user when the login is allowed; raise a BusinessError if not.

    The failed-login count and the lock are saved even when the login fails.
    """
    try:
        user = find_user(session, username)
        if user is None:
            # Do the same work as a real check, so the time taken does not
            # show which usernames exist.
            passwords.verify_password(password, _dummy_hash())
            raise LoginFailed()
        if user.is_locked:
            raise AccountLocked()
        if not user.is_active:
            raise AccountInactive()
        if not passwords.verify_password(password, user.password_hash):
            raise _record_failed_login(session, user)
        user.failed_login_count = 0
        if passwords.needs_rehash(user.password_hash):
            user.password_hash = passwords.hash_password(password)
        session.commit()
        return user
    except (LoginFailed, AccountLocked, AccountInactive):
        raise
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


def _record_failed_login(session: Session, user: User) -> LoginFailed | AccountLocked:
    """Count the wrong password, lock if needed, save, and return the error."""
    user.failed_login_count += 1
    lock = user.failed_login_count >= MAX_FAILED_LOGINS and not (
        user.is_administrator and not other_available_administrators(session, user)
    )
    if lock:
        user.is_locked = True
    session.commit()
    return AccountLocked() if lock else LoginFailed()


_dummy_hashes: dict[int, str] = {}


def _dummy_hash() -> str:
    rounds = passwords.ITERATIONS
    if rounds not in _dummy_hashes:
        _dummy_hashes[rounds] = passwords.hash_password("not a real password")
    return _dummy_hashes[rounds]
