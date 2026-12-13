"""Salesmen and doctors (WP04-B2), and the basic route calls (see routes.py)."""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Doctor, Route, Salesman
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster
from pharmacy.services.masters._common import clean_text

_ROUTES = CodeNameMaster(Route, "route", "routes", 10, 50, 9_999_999_999)
_SALESMEN = CodeNameMaster(Salesman, "salesman", "salesmen", 10, 50, 9_999_999_999)
_DOCTORS = CodeNameMaster(Doctor, "doctor", "doctors", 10, 50, 9_999_999_999)


def create_route(session: Session, user: User, code: str, name: str) -> Route:
    return _ROUTES.create(session, user, code, name)


def search_routes(session: Session, text: str = "") -> list[Route]:
    return _ROUTES.search(session, text)


def next_salesman_code(session: Session) -> str:
    return _SALESMEN.next_code(session)


def create_salesman(
    session: Session, user: User, code: str, name: str, area: str = ""
) -> Salesman:
    return _SALESMEN.create(session, user, code, name, area=_area(area))


def update_salesman(
    session: Session, user: User, salesman_id: int, name: str, area: str
) -> Salesman:
    """Change the name and area, keeping the code fixed."""
    return _SALESMEN.update(session, user, salesman_id, name, area=_area(area))


def delete_salesman(session: Session, user: User, salesman_id: int) -> None:
    _SALESMEN.delete(session, user, salesman_id)


def search_salesmen(session: Session, text: str = "") -> list[Salesman]:
    return _SALESMEN.search(session, text)


def next_doctor_code(session: Session) -> str:
    return _DOCTORS.next_code(session)


def create_doctor(session: Session, user: User, code: str, name: str) -> Doctor:
    return _DOCTORS.create(session, user, code, name)


def update_doctor(session: Session, user: User, doctor_id: int, name: str) -> Doctor:
    return _DOCTORS.update(session, user, doctor_id, name)


def delete_doctor(session: Session, user: User, doctor_id: int) -> None:
    _DOCTORS.delete(session, user, doctor_id)


def search_doctors(session: Session, text: str = "") -> list[Doctor]:
    return _DOCTORS.search(session, text)


def _area(area: str) -> str:
    return clean_text(area, "salesman area", 50)
