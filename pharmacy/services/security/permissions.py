"""Administrator check shared by the security services (FR-SEC-02, FR-SEC-04)."""

from sqlalchemy.orm import Session

from pharmacy.common.errors import NotAllowed
from pharmacy.db.models.security import User


def require_administrator(session: Session, acting_user: User) -> User:
    """Return the acting user, read again, if they are an available administrator.

    The user is read again because their flags may have changed since login.
    """
    actor = session.get(User, acting_user.id)
    if actor is None or not (
        actor.is_administrator and actor.is_active and not actor.is_locked
    ):
        raise NotAllowed()
    return actor
