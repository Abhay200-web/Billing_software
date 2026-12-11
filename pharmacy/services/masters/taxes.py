"""Tax master: the GST rates that products pick (WP03-B3, FR-MST-06).

The user types one GST rate. CGST and SGST are half of it each, and IGST is
all of it, so the three can never disagree.

Changing a rate affects new bills only: every bill line keeps the rates it
was sold at (WP07). As in the legacy tax form, two codes cannot have the same
rate. There are no VAT or CST codes (decision D16).
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotFound
from pharmacy.db.models.masters import Tax
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_text,
    ensure_unused,
    get_or_not_found,
)
from pharmacy.services.security import activity

SCREEN_TAXES = "taxes"
CODE_LENGTH = 5
NAME_LENGTH = 40

TAX_CODE_TAKEN = "That tax code is already used."
TAX_IN_USE = "This tax code is used by other records, so it cannot be deleted."

_TWO_DECIMALS = Decimal("0.01")


@dataclass(frozen=True)
class TaxRates:
    """Percentages: Decimal("2.50") means 2.5%."""

    cgst: Decimal
    sgst: Decimal
    igst: Decimal


def create_tax(
    session: Session, user: User, code: str, name: str, gst_rate: str | int | Decimal
) -> Tax:
    with unit_of_work(session, on_conflict=TAX_CODE_TAKEN):
        tax = Tax(code=clean_text(code, "tax code", CODE_LENGTH, required=True))
        _fill(session, tax, name, gst_rate)
        if session.scalar(select(Tax.id).where(Tax.code == tax.code)):
            raise InvalidInput(TAX_CODE_TAKEN)
        session.add(tax)
        _log(session, user, "Create tax", f"{_about(tax)}; rate: {tax.igst_rate}%")
        return tax


def update_tax(
    session: Session, user: User, tax_id: int, name: str, gst_rate: str | int | Decimal
) -> Tax:
    """Change the name and the rate. The code stays the same."""
    with unit_of_work(session):
        tax = get_or_not_found(session, Tax, tax_id, "tax code")
        old_rate = tax.igst_rate
        _fill(session, tax, name, gst_rate)
        rate = f"{tax.igst_rate}%"
        if tax.igst_rate != old_rate:
            rate = f"{old_rate}% changed to {rate}"
        _log(session, user, "Update tax", f"{_about(tax)}; rate: {rate}")
        return tax


def delete_tax(session: Session, user: User, tax_id: int) -> None:
    with unit_of_work(session, on_conflict=TAX_IN_USE):
        tax = get_or_not_found(session, Tax, tax_id, "tax code")
        ensure_unused(session, tax, TAX_IN_USE)
        session.delete(tax)
        _log(session, user, "Delete tax", f"{_about(tax)}; rate: {tax.igst_rate}%")


def search_taxes(session: Session, text: str = "") -> list[Tax]:
    """Find by part of the code or name, lowest rate first."""
    key = text.strip().upper()
    query = select(Tax).order_by(Tax.igst_rate, Tax.code)
    if key:
        query = query.where(
            or_(
                Tax.code.contains(key, autoescape=True),
                Tax.name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def tax_for_code(session: Session, code: str) -> TaxRates:
    """Return the rates of a tax code, for billing and purchase."""
    key = code.strip().upper()
    tax = session.scalars(select(Tax).where(Tax.code == key)).one_or_none()
    if tax is None:
        raise NotFound(f"There is no tax code '{key}'.")
    return TaxRates(cgst=tax.cgst_rate, sgst=tax.sgst_rate, igst=tax.igst_rate)


def _fill(session: Session, tax: Tax, name: str, gst_rate: str | int | Decimal) -> None:
    rates = _split_rate(gst_rate)
    tax_name = clean_text(name, "tax name", NAME_LENGTH, required=True)
    same_rate = session.scalar(
        select(Tax.code).where(Tax.igst_rate == rates.igst, Tax.code != tax.code)
    )
    if same_rate is not None:
        raise InvalidInput(f"Tax code {same_rate} already has the rate {rates.igst}%.")
    tax.name = tax_name
    tax.cgst_rate, tax.sgst_rate, tax.igst_rate = rates.cgst, rates.sgst, rates.igst


def _split_rate(gst_rate: str | int | Decimal) -> TaxRates:
    """Check the typed GST rate and split it into CGST, SGST and IGST."""
    if isinstance(gst_rate, float):
        raise TypeError("Pass a tax rate as text, int or Decimal, never float.")
    try:
        total = Decimal(gst_rate)
    except InvalidOperation:
        raise InvalidInput("Enter the GST rate as a number, for example 5.") from None
    if not total.is_finite() or not 0 <= total <= 100:
        raise InvalidInput("The GST rate must be from 0 to 100.")
    half = (total / 2).quantize(_TWO_DECIMALS)
    if half * 2 != total:
        raise InvalidInput(
            "The GST rate must split into equal CGST and SGST with 2 decimals."
        )
    half = abs(half)  # "-0" is 0
    return TaxRates(cgst=half, sgst=half, igst=half * 2)


def _about(tax: Tax) -> str:
    return f"tax: {tax.code} {tax.name}"


def _log(session: Session, user: User, action: str, details: str) -> None:
    activity.log(session, user, SCREEN_TAXES, action, details)
