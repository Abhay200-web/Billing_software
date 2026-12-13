"""Suppliers (WP04-B2, FR-MST-09). Balances belong to the purchase services."""

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Supplier
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_number_code,
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity

SCREEN_SUPPLIERS = "suppliers"
_HIGHEST_CODE = 9_999_999_999


@dataclass(frozen=True)
class SupplierDetails:
    name: str
    address_line_1: str = ""
    address_line_2: str = ""
    address_line_3: str = ""
    phone: str = ""
    gstin: str = ""


def next_supplier_code(session: Session) -> str:
    return next_code(session.scalars(select(Supplier.code)), _HIGHEST_CODE)


def create_supplier(
    session: Session, user: User, code: str, details: SupplierDetails
) -> Supplier:
    taken = "That supplier code is already used."
    with unit_of_work(session, on_conflict=taken):
        code = clean_number_code(code, "supplier code", _HIGHEST_CODE, 0)
        if session.scalar(select(Supplier.id).where(Supplier.code == code)):
            raise InvalidInput(taken)
        supplier = Supplier(code=code)
        _fill(supplier, details)
        session.add(supplier)
        _log(session, user, "Create supplier", supplier)
        return supplier


def update_supplier(
    session: Session, user: User, supplier_id: int, details: SupplierDetails
) -> Supplier:
    """Replace the details; the code stays the same."""
    with unit_of_work(session):
        supplier = get_or_not_found(session, Supplier, supplier_id, "supplier")
        _fill(supplier, details)
        _log(session, user, "Update supplier", supplier)
        return supplier


def delete_supplier(session: Session, user: User, supplier_id: int) -> None:
    message = "This supplier is used by other records, so it cannot be deleted."
    with unit_of_work(session, on_conflict=message):
        supplier = get_or_not_found(session, Supplier, supplier_id, "supplier")
        ensure_unused(session, supplier, message)
        session.delete(supplier)
        _log(session, user, "Delete supplier", supplier)


def search_suppliers(session: Session, text: str = "") -> list[Supplier]:
    """Find by part of the code or name, sorted by name."""
    key = text.strip().upper()
    query = select(Supplier).order_by(Supplier.name, Supplier.code)
    if key:
        query = query.where(
            or_(
                Supplier.code.contains(key, autoescape=True),
                Supplier.name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def supplier_warnings(supplier: Supplier) -> tuple[str, ...]:
    """Warn without blocking the save."""
    if len(supplier.gstin) != 15:
        return ("Supplier GSTIN is missing or is not 15 characters long.",)
    return ()


def _fill(supplier: Supplier, details: SupplierDetails) -> None:
    supplier.name = clean_text(details.name, "supplier name", 50, required=True)
    for key in ("address_line_1", "address_line_2", "address_line_3", "phone"):
        label = key.replace("_", " ")
        setattr(supplier, key, clean_text(getattr(details, key), label, 50))
    supplier.gstin = details.gstin.strip().upper()


def _log(session: Session, user: User, action: str, supplier: Supplier) -> None:
    details = f"supplier: {supplier.code} {supplier.name}"
    activity.log(session, user, SCREEN_SUPPLIERS, action, details)
