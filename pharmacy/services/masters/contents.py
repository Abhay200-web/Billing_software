"""Contents: generic or salt names (WP03-B2, FR-MST-05)."""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Content
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster

_MASTER = CodeNameMaster(Content, label="content", screen="contents")


def next_content_code(session: Session) -> str:
    """Suggest a code for a new content. The user may type another one."""
    return _MASTER.next_code(session)


def create_content(session: Session, user: User, code: str, name: str) -> Content:
    return _MASTER.create(session, user, code, name)


def update_content(session: Session, user: User, content_id: int, name: str) -> Content:
    """Change the name. The code stays the same."""
    return _MASTER.update(session, user, content_id, name)


def delete_content(session: Session, user: User, content_id: int) -> None:
    """Delete a content that no other record uses."""
    _MASTER.delete(session, user, content_id)


def search_contents(session: Session, text: str = "") -> list[Content]:
    """Find by part of the code or name, sorted by name."""
    return _MASTER.search(session, text)
