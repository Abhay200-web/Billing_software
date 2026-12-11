"""One unit of work: save everything or nothing.

Every service function that changes data runs inside ``unit_of_work``, so a
business document and its activity log entry are saved or undone together.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput


@contextmanager
def unit_of_work(session: Session, on_conflict: str | None = None) -> Iterator[None]:
    """Commit on success, roll back on any error.

    on_conflict: the message to show when the database refuses the change
    because another PC saved something a moment earlier, for example the same
    code. Without it, the database error is raised as it is.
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
