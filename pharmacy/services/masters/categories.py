"""Product categories (WP03-B2, FR-MST-04)."""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Category
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster

_MASTER = CodeNameMaster(Category, label="category", screen="categories")


def next_category_code(session: Session) -> str:
    """Suggest a code for a new category. The user may type another one."""
    return _MASTER.next_code(session)


def create_category(session: Session, user: User, code: str, name: str) -> Category:
    return _MASTER.create(session, user, code, name)


def update_category(
    session: Session, user: User, category_id: int, name: str
) -> Category:
    """Change the name. The code stays the same."""
    return _MASTER.update(session, user, category_id, name)


def delete_category(session: Session, user: User, category_id: int) -> None:
    """Delete a category that no other record uses."""
    _MASTER.delete(session, user, category_id)


def search_categories(session: Session, text: str = "") -> list[Category]:
    """Find by part of the code or name, sorted by name."""
    return _MASTER.search(session, text)
