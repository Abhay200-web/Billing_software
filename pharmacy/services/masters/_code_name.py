"""Shared rules for masters that are only a code and a name (WP03-B2).

Category, content and store work the same way. Each has a small service, which
passes its CodeNameMaster here.
"""

from dataclasses import dataclass
from typing import Generic, TypeVar

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Category, Content, Doctor, Route, Salesman, Store
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity

CODE_LENGTH = 5
NAME_LENGTH = 40
HIGHEST_CODE = 99_999

Row = TypeVar("Row", Category, Content, Store, Route, Salesman, Doctor)


@dataclass(frozen=True)
class CodeNameMaster(Generic[Row]):
    model: type[Row]
    label: str  # "category", used in messages and in the activity log
    screen: str
    code_length: int = CODE_LENGTH
    name_length: int = NAME_LENGTH
    highest_code: int = HIGHEST_CODE

    def next_code(self, session: Session) -> str:
        return next_code(session.scalars(select(self.model.code)), self.highest_code)

    def create(self, session: Session, user: User, code: str, name: str) -> Row:
        taken = f"That {self.label} code is already used."
        with unit_of_work(session, on_conflict=taken):
            code = clean_text(
                code, f"{self.label} code", self.code_length, required=True
            )
            name = self._name(name)
            if session.scalar(select(self.model.id).where(self.model.code == code)):
                raise InvalidInput(taken)
            row = self.model(code=code, name=name)
            session.add(row)
            self._log(session, user, "Create", row)
            return row

    def update(self, session: Session, user: User, row_id: int, name: str) -> Row:
        """Change the name. The code stays the same."""
        with unit_of_work(session):
            row = get_or_not_found(session, self.model, row_id, self.label)
            row.name = self._name(name)
            self._log(session, user, "Update", row)
            return row

    def delete(self, session: Session, user: User, row_id: int) -> None:
        in_use = f"This {self.label} is used by other records, so it cannot be deleted."
        with unit_of_work(session, on_conflict=in_use):
            row = get_or_not_found(session, self.model, row_id, self.label)
            ensure_unused(session, row, in_use)
            session.delete(row)
            self._log(session, user, "Delete", row)

    def search(self, session: Session, text: str = "") -> list[Row]:
        """Find by part of the code or name, sorted by name."""
        key = text.strip().upper()
        query = select(self.model).order_by(self.model.name, self.model.code)
        if key:
            query = query.where(
                or_(
                    self.model.code.contains(key, autoescape=True),
                    self.model.name.contains(key, autoescape=True),
                )
            )
        return list(session.scalars(query))

    def _name(self, name: str) -> str:
        return clean_text(name, f"{self.label} name", self.name_length, required=True)

    def _log(self, session: Session, user: User, verb: str, row: Row) -> None:
        details = f"{self.label}: {row.code} {row.name}"
        activity.log(session, user, self.screen, f"{verb} {self.label}", details)
