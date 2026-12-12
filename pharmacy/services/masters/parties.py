"""Basic customer lookup masters; remaining WP04-B2/B3 features follow later."""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Doctor, Route, Salesman
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster

_ROUTES = CodeNameMaster(Route, "route", "routes", 10, 50, 9_999_999_999)
_SALESMEN = CodeNameMaster(Salesman, "salesman", "salesmen", 10, 50, 9_999_999_999)
_DOCTORS = CodeNameMaster(Doctor, "doctor", "doctors", 10, 50, 9_999_999_999)


def create_route(session: Session, user: User, code: str, name: str) -> Route:
    return _ROUTES.create(session, user, code, name)


def search_routes(session: Session, text: str = "") -> list[Route]:
    return _ROUTES.search(session, text)


def create_salesman(session: Session, user: User, code: str, name: str) -> Salesman:
    return _SALESMEN.create(session, user, code, name)


def search_salesmen(session: Session, text: str = "") -> list[Salesman]:
    return _SALESMEN.search(session, text)


def create_doctor(session: Session, user: User, code: str, name: str) -> Doctor:
    return _DOCTORS.create(session, user, code, name)


def search_doctors(session: Session, text: str = "") -> list[Doctor]:
    return _DOCTORS.search(session, text)
