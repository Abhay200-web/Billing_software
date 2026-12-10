"""User management for administrators (FR-SEC-04, decision D14).

Every change needs an active administrator, except creating the very first
administrator on a new database. The last available administrator can never
be switched off or lose the administrator flag, so the shop cannot lock itself
out. Each function is one unit of work: it saves everything or nothing.
"""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.security import User, UserAccess
from pharmacy.services.security.passwords import hash_password, validate_new_password

USERNAME_MAX_LENGTH = 50
LAST_ADMINISTRATOR_MESSAGE = "At least one active administrator must remain."
USERNAME_TAKEN_MESSAGE = "That username is already taken."


def find_user(session: Session, username: str) -> User | None:
    """Find a user by name, ignoring capitals and surrounding spaces."""
    key = username.strip().lower()
    return session.scalars(
        select(User).where(func.lower(User.username) == key)
    ).one_or_none()


def other_available_administrators(session: Session, user: User) -> int:
    """Count active, unlocked administrators other than this user."""
    return session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.is_administrator.is_(True),
            User.is_active.is_(True),
            User.is_locked.is_(False),
            User.id != user.id,
        )
    )


def create_first_administrator(session: Session, username: str, password: str) -> User:
    """Create the first administrator. Allowed only while there are no users."""
    with _unit_of_work(session, on_conflict=USERNAME_TAKEN_MESSAGE):
        if session.scalar(select(func.count()).select_from(User)):
            raise NotAllowed("The first administrator has already been created.")
        return _add_user(session, username, password, is_administrator=True)


def create_user(
    session: Session,
    acting_user: User,
    username: str,
    password: str,
    *,
    is_administrator: bool = False,
    screens: Iterable[str] = (),
) -> User:
    """Create a user. A restricted user may open only the given screens."""
    with _unit_of_work(session, on_conflict=USERNAME_TAKEN_MESSAGE):
        _require_administrator(session, acting_user)
        user = _add_user(session, username, password, is_administrator)
        codes = dict.fromkeys(_screen(code) for code in screens)  # no repeats
        user.access = [UserAccess(screen_code=code) for code in codes]
        return user


def change_password(
    session: Session, acting_user: User, user_id: int, new_password: str
) -> None:
    with _unit_of_work(session):
        _require_administrator(session, acting_user)
        validate_new_password(new_password)
        _get_user(session, user_id).password_hash = hash_password(new_password)


def set_active(session: Session, acting_user: User, user_id: int, active: bool) -> None:
    """Switch a user on or off. A switched-off user keeps their history."""
    with _unit_of_work(session):
        _require_administrator(session, acting_user)
        user = _get_user(session, user_id)
        if not active:
            _keep_an_administrator(session, user)
        user.is_active = active


def set_administrator(
    session: Session, acting_user: User, user_id: int, is_administrator: bool
) -> None:
    with _unit_of_work(session):
        _require_administrator(session, acting_user)
        user = _get_user(session, user_id)
        if not is_administrator:
            _keep_an_administrator(session, user)
        user.is_administrator = is_administrator


def set_screen_access(
    session: Session, acting_user: User, user_id: int, screens: Mapping[str, bool]
) -> None:
    """Replace the user's screen access with the given screens."""
    with _unit_of_work(session):
        _require_administrator(session, acting_user)
        user = _get_user(session, user_id)
        user.access.clear()
        session.flush()  # remove the old rows before adding new ones
        user.access.extend(
            UserAccess(screen_code=_screen(code), is_allowed=allowed)
            for code, allowed in screens.items()
        )


def unlock(session: Session, acting_user: User, user_id: int) -> None:
    """Unlock a user locked by wrong passwords, and reset the count (D14)."""
    with _unit_of_work(session):
        _require_administrator(session, acting_user)
        user = _get_user(session, user_id)
        user.is_locked = False
        user.failed_login_count = 0


@contextmanager
def _unit_of_work(session: Session, on_conflict: str | None = None) -> Iterator[None]:
    """Commit on success, roll back on any error.

    on_conflict: the message to show when the database refuses a duplicate
    (another PC saved the same username a moment earlier).
    """
    try:
        yield
        session.commit()
    except IntegrityError:
        session.rollback()
        if on_conflict is None:
            raise
        raise InvalidInput(on_conflict) from None
    except Exception:
        session.rollback()
        raise


def _require_administrator(session: Session, acting_user: User) -> None:
    # Read the acting user again: their flags may have changed since login.
    actor = session.get(User, acting_user.id)
    if actor is None or not (
        actor.is_administrator and actor.is_active and not actor.is_locked
    ):
        raise NotAllowed()


def _keep_an_administrator(session: Session, user: User) -> None:
    if user.is_administrator and not other_available_administrators(session, user):
        raise NotAllowed(LAST_ADMINISTRATOR_MESSAGE)


def _get_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFound("That user was not found.")
    return user


def _add_user(
    session: Session, username: str, password: str, is_administrator: bool
) -> User:
    name = username.strip()
    if not name:
        raise InvalidInput("Enter a username.")
    if len(name) > USERNAME_MAX_LENGTH:
        raise InvalidInput(
            f"The username can have at most {USERNAME_MAX_LENGTH} characters."
        )
    if find_user(session, name) is not None:
        raise InvalidInput(f"The username '{name}' is already taken.")
    validate_new_password(password)
    user = User(
        username=name,
        password_hash=hash_password(password),
        is_administrator=is_administrator,
    )
    session.add(user)
    return user


def _screen(code: str) -> str:
    screen = code.strip()
    if not screen:
        raise InvalidInput("A screen name is empty.")
    return screen
