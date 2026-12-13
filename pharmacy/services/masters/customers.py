"""Customer identity and warnings (WP04-B1, FR-MST-08).

Balances, credit enforcement and release-list actions belong to their document
services. Saving identity details never creates accounting entries.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotFound
from pharmacy.common.money import RupeeInput, to_rupees
from pharmacy.db.models.masters import Customer, Doctor, Route, Salesman
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity


@dataclass(frozen=True)
class CustomerDetails:
    name: str
    address_line_1: str = ""
    address_line_2: str = ""
    address_line_3: str = ""
    place: str = ""
    area: str = ""
    pincode: str = ""
    phone: str = ""
    email: str = ""
    gstin: str = ""
    drug_licence_1: str = ""
    drug_licence_2: str = ""
    cst_number: str = ""
    kgst_number: str = ""
    credit_limit: RupeeInput = "0.00"
    credit_days: int = 0
    route_id: int | None = None
    salesman_id: int | None = None
    doctor_id: int | None = None


def next_customer_code(session: Session) -> str:
    """Suggest an unused numeric code; other text codes are also allowed."""
    return next_code(session.scalars(select(Customer.code)), 9_999_999_999)


def create_customer(
    session: Session, user: User, code: str, details: CustomerDetails
) -> Customer:
    taken = "That customer code is already used."
    with unit_of_work(session, on_conflict=taken):
        code = clean_text(code, "customer code", 10, required=True)
        if session.scalar(select(Customer.id).where(Customer.code == code)):
            raise InvalidInput(taken)
        customer = Customer(code=code)
        _fill(session, customer, details)
        session.add(customer)
        _log(session, user, "Create customer", customer)
        return customer


def update_customer(
    session: Session, user: User, customer_id: int, details: CustomerDetails
) -> Customer:
    """Replace details; the customer code remains fixed."""
    with unit_of_work(session):
        customer = get_or_not_found(session, Customer, customer_id, "customer")
        _fill(session, customer, details)
        _log(session, user, "Update customer", customer)
        return customer


def delete_customer(session: Session, user: User, customer_id: int) -> None:
    message = "This customer is used by other records, so it cannot be deleted."
    with unit_of_work(session, on_conflict=message):
        customer = get_or_not_found(session, Customer, customer_id, "customer")
        ensure_unused(session, customer, message)
        session.delete(customer)
        _log(session, user, "Delete customer", customer)


def search_customers(session: Session, text: str = "") -> list[Customer]:
    key = text.strip().upper()
    query = select(Customer).order_by(Customer.name, Customer.code)
    if key:
        query = query.where(
            or_(
                Customer.code.contains(key, autoescape=True),
                Customer.name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def customer_for_code(session: Session, code: str) -> Customer:
    key = code.strip().upper()
    customer = session.scalar(select(Customer).where(Customer.code == key))
    if customer is None:
        raise NotFound(f"There is no customer with the code '{key}'.")
    return customer


def customer_warnings(customer: Customer) -> tuple[str, ...]:
    """Warn without blocking saves. Billing's KFC flag also needs the cess setting."""
    if len(customer.gstin.strip()) != 15:
        return ("Customer GSTIN is missing or is not 15 characters long.",)
    return ()


def _fill(session: Session, customer: Customer, details: CustomerDetails) -> None:
    customer.name = clean_text(details.name, "customer name", 50, required=True)
    for key, length in {
        "address_line_1": 50,
        "address_line_2": 50,
        "address_line_3": 50,
        "place": 50,
        "area": 50,
        "pincode": 15,
        "phone": 50,
        "drug_licence_1": 25,
        "drug_licence_2": 25,
        "cst_number": 25,
        "kgst_number": 25,
    }.items():
        setattr(
            customer,
            key,
            clean_text(getattr(details, key), key.replace("_", " "), length),
        )
    customer.email = clean_text(details.email, "email", 35, capitals=False)
    customer.gstin = details.gstin.strip().upper()
    limit = to_rupees(details.credit_limit)
    if not 0 <= limit <= Decimal("9999999999.99"):
        raise InvalidInput("The credit limit must be from 0 to 9999999999.99 rupees.")
    customer.credit_limit = limit
    if type(details.credit_days) is not int or not 0 <= details.credit_days <= 9999:
        raise InvalidInput("The allowed days must be a whole number from 0 to 9999.")
    customer.credit_days = details.credit_days
    for key, model, label in (
        ("route_id", Route, "route"),
        ("salesman_id", Salesman, "salesman"),
        ("doctor_id", Doctor, "doctor"),
    ):
        value = getattr(details, key)
        if value is not None:
            if type(value) is not int or value < 1:
                raise InvalidInput(f"Choose a valid {label}.")
            get_or_not_found(session, model, value, label)
        setattr(customer, key, value)


def _log(session: Session, user: User, action: str, customer: Customer) -> None:
    activity.log(
        session, user, "customers", action, f"customer: {customer.code} {customer.name}"
    )
