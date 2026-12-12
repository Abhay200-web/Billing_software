"""Stores and godowns (WP03-B4, FR-MST-07)."""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Store
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster

_MASTER = CodeNameMaster(Store, label="store", screen="stores")


def next_store_code(session: Session) -> str:
    """Suggest a code for a new store. The user may type another one."""
    return _MASTER.next_code(session)


def create_store(session: Session, user: User, code: str, name: str) -> Store:
    return _MASTER.create(session, user, code, name)


def update_store(session: Session, user: User, store_id: int, name: str) -> Store:
    """Change the name. The code stays the same."""
    return _MASTER.update(session, user, store_id, name)


def delete_store(session: Session, user: User, store_id: int) -> None:
    """Delete a store that no other record uses."""
    _MASTER.delete(session, user, store_id)


def search_stores(session: Session, text: str = "") -> list[Store]:
    """Find by part of the code or name, sorted by name."""
    return _MASTER.search(session, text)
