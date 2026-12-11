"""Helpers shared by every master service (WP3, WP4)."""

from collections.abc import Iterable
from typing import TypeVar

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.base import Base

Model = TypeVar("Model", bound=Base)


def clean_text(
    value: str,
    label: str,
    max_length: int,
    *,
    required: bool = False,
    capitals: bool = True,
) -> str:
    """Trim, capitalise and check one typed field.

    The legacy program saves master text in capitals. label is used in the
    message, for example "company name".
    """
    text = value.strip()
    if capitals:
        text = text.upper()
    if required and not text:
        raise InvalidInput(f"Enter the {label}.")
    if len(text) > max_length:
        raise InvalidInput(f"The {label} can have at most {max_length} characters.")
    return text


def clean_number_code(text: str, label: str, highest: int, width: int) -> str:
    """Check a typed code that is a number from 1 to highest; pad it with zeros."""
    code = text.strip()
    if not code:
        raise InvalidInput(f"Enter the {label}.")
    if not (code.isascii() and code.isdecimal()) or not 1 <= int(code) <= highest:
        raise InvalidInput(f"The {label} must be a number from 1 to {highest}.")
    return str(int(code)).zfill(width)


def next_code(codes: Iterable[str], highest: int, width: int = 0) -> str:
    """Suggest the next free number as a code, padded with zeros to the width.

    It is one more than the largest number in use. When that passes the
    highest allowed number, it is the first unused number. Codes that are not
    numbers are ignored.
    """
    used = {int(code) for code in codes if code.isascii() and code.isdecimal()}
    number = max(used, default=0) + 1
    if number > highest:
        number = next((n for n in range(1, highest + 1) if n not in used), 0)
    if not number:
        raise NotAllowed(f"All codes up to {highest} are in use.")
    return str(number).zfill(width)


def get_or_not_found(
    session: Session, model: type[Model], row_id: int, label: str
) -> Model:
    """Load a record, or tell the user that it no longer exists."""
    row = session.get(model, row_id)
    if row is None:
        raise NotFound(f"That {label} was not found.")
    return row


def ensure_unused(session: Session, row: Base, message: str) -> None:
    """Refuse when any other table refers to this record.

    The tables are found from the foreign keys in the models, so a new table
    is covered without changing this function. Rows that belong to the record
    and are deleted with it (ON DELETE CASCADE) do not count as use.
    """
    target = row.__table__
    for table in Base.metadata.tables.values():
        for key in table.foreign_keys:
            if key.column.table is not target or key.ondelete == "CASCADE":
                continue
            if session.scalar(select(exists().where(key.parent == row.id))):
                raise NotAllowed(message)
