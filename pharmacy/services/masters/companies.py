"""Companies and their divisions (WP03-B2, FR-MST-02, FR-MST-03).

Rules taken from the legacy company form:
- A company code is a number from 001 to 999. Product codes start with it, so
  it cannot be changed after the company is created.
- The name and the short name are required. The short name prints on bills.
- A company has up to 39 numbered divisions.

Unlike the legacy form, a company or division used by another record cannot be
deleted, and deleting a company also deletes its divisions.
"""

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Company, Division
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity

SCREEN_COMPANIES = "companies"
HIGHEST_COMPANY_CODE = 999
COMPANY_CODE_WIDTH = 3
HIGHEST_DIVISION_NUMBER = 39

COMPANY_CODE_TAKEN = "That company code is already used."
DIVISION_NUMBER_TAKEN = "That division number is already used in this company."
COMPANY_IN_USE = "This company is used by other records, so it cannot be deleted."
DIVISION_IN_USE = "This division is used by other records, so it cannot be deleted."


@dataclass(frozen=True)
class CompanyDetails:
    """Everything on the company form except the code and the divisions."""

    name: str
    short_name: str
    place: str = ""
    address: str = ""
    phone: str = ""
    account_code: str = ""
    group_code: str = ""
    ftp_folder: str = ""


def next_company_code(session: Session) -> str:
    """Suggest a code for a new company. The user may type another one."""
    codes = session.scalars(select(Company.code))
    return next_code(codes, HIGHEST_COMPANY_CODE, COMPANY_CODE_WIDTH)


def create_company(
    session: Session, user: User, code: str, details: CompanyDetails
) -> Company:
    with unit_of_work(session, on_conflict=COMPANY_CODE_TAKEN):
        company = Company(code=_company_code(code))
        _fill(company, details)
        if session.scalar(select(Company.id).where(Company.code == company.code)):
            raise InvalidInput(COMPANY_CODE_TAKEN)
        session.add(company)
        _log(session, user, "Create company", _about(company))
        return company


def update_company(
    session: Session, user: User, company_id: int, details: CompanyDetails
) -> Company:
    """Replace the company's details. The code stays the same."""
    with unit_of_work(session):
        company = get_or_not_found(session, Company, company_id, "company")
        _fill(company, details)
        _log(session, user, "Update company", _about(company))
        return company


def delete_company(session: Session, user: User, company_id: int) -> None:
    """Delete an unused company together with its divisions."""
    with unit_of_work(session, on_conflict=COMPANY_IN_USE):
        company = get_or_not_found(session, Company, company_id, "company")
        ensure_unused(session, company, COMPANY_IN_USE)
        for division in company.divisions:
            ensure_unused(session, division, COMPANY_IN_USE)
        session.delete(company)
        _log(session, user, "Delete company", _about(company))


def search_companies(session: Session, text: str = "") -> list[Company]:
    """Find companies by part of the code, name or short name, sorted by name."""
    key = text.strip().upper()
    query = select(Company).order_by(Company.name, Company.code)
    if key:
        query = query.where(
            or_(
                Company.code.contains(key, autoescape=True),
                Company.name.contains(key, autoescape=True),
                Company.short_name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def add_division(
    session: Session,
    user: User,
    company_id: int,
    number: int,
    name: str,
    ftp_folder: str = "",
) -> Division:
    with unit_of_work(session, on_conflict=DIVISION_NUMBER_TAKEN):
        company = get_or_not_found(session, Company, company_id, "company")
        if not 1 <= number <= HIGHEST_DIVISION_NUMBER:
            raise InvalidInput(
                f"The division number must be from 1 to {HIGHEST_DIVISION_NUMBER}."
            )
        if any(division.number == number for division in company.divisions):
            raise InvalidInput(DIVISION_NUMBER_TAKEN)
        division = Division(number=number)
        _fill_division(division, name, ftp_folder)
        company.divisions.append(division)
        _log(session, user, "Create division", _about_division(division))
        return division


def update_division(
    session: Session, user: User, division_id: int, name: str, ftp_folder: str
) -> Division:
    """Replace the division's name and folder. The number stays the same."""
    with unit_of_work(session):
        division = get_or_not_found(session, Division, division_id, "division")
        _fill_division(division, name, ftp_folder)
        _log(session, user, "Update division", _about_division(division))
        return division


def delete_division(session: Session, user: User, division_id: int) -> None:
    with unit_of_work(session, on_conflict=DIVISION_IN_USE):
        division = get_or_not_found(session, Division, division_id, "division")
        ensure_unused(session, division, DIVISION_IN_USE)
        _log(session, user, "Delete division", _about_division(division))
        # Leaving the company's list deletes it, and keeps the loaded list right.
        division.company.divisions.remove(division)


def list_divisions(session: Session, company_id: int) -> list[Division]:
    """The company's divisions, sorted by name as in the legacy lists."""
    return list(
        session.scalars(
            select(Division)
            .where(Division.company_id == company_id)
            .order_by(Division.name, Division.number)
        )
    )


def _company_code(text: str) -> str:
    code = text.strip()
    if not code:
        raise InvalidInput("Enter the company code.")
    if not (code.isascii() and code.isdecimal()) or not (
        1 <= int(code) <= HIGHEST_COMPANY_CODE
    ):
        raise InvalidInput(
            f"The company code must be a number from 1 to {HIGHEST_COMPANY_CODE}."
        )
    return str(int(code)).zfill(COMPANY_CODE_WIDTH)


def _fill(company: Company, details: CompanyDetails) -> None:
    company.name = clean_text(details.name, "company name", 50, required=True)
    company.short_name = clean_text(details.short_name, "short name", 7, required=True)
    company.place = clean_text(details.place, "place", 50)
    company.address = clean_text(details.address, "address", 150)
    company.phone = clean_text(details.phone, "phone number", 30)
    company.account_code = clean_text(
        details.account_code, "account code", 8, capitals=False
    )
    company.group_code = clean_text(details.group_code, "group", 2)
    company.ftp_folder = clean_text(details.ftp_folder, "FTP folder", 15)


def _fill_division(division: Division, name: str, ftp_folder: str) -> None:
    division.name = clean_text(name, "division name", 40, required=True)
    division.ftp_folder = clean_text(ftp_folder, "FTP folder", 15)


def _about(company: Company) -> str:
    return f"company: {company.code} {company.name}"


def _about_division(division: Division) -> str:
    return f"{_about(division.company)}; division: {division.number} {division.name}"


def _log(session: Session, user: User, action: str, details: str) -> None:
    activity.log(session, user, SCREEN_COMPANIES, action, details)
