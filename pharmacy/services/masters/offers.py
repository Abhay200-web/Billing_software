"""Free offer master and dated lookup (WP04-B4, FR-MST-16)."""

import datetime as dt
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import FreeOffer, Product
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import ensure_unused, get_or_not_found
from pharmacy.services.security import activity


@dataclass(frozen=True)
class OfferDetails:
    product_id: int
    qualifying_quantity: int
    free_quantity: int
    starts_on: dt.date
    ends_on: dt.date


def create_offer(session: Session, user: User, details: OfferDetails) -> FreeOffer:
    with unit_of_work(session):
        offer = FreeOffer()
        _fill(session, offer, details)
        session.add(offer)
        session.flush()
        _log(session, user, "Create offer", offer)
    return offer


def update_offer(
    session: Session, user: User, offer_id: int, details: OfferDetails
) -> FreeOffer:
    with unit_of_work(session):
        offer = get_or_not_found(session, FreeOffer, offer_id, "offer")
        _fill(session, offer, details)
        _log(session, user, "Update offer", offer)
    return offer


def delete_offer(session: Session, user: User, offer_id: int) -> None:
    message = "This offer is used by other records, so it cannot be deleted."
    with unit_of_work(session, on_conflict=message):
        offer = get_or_not_found(session, FreeOffer, offer_id, "offer")
        ensure_unused(session, offer, message)
        _log(session, user, "Delete offer", offer)
        session.delete(offer)


def search_offers(session: Session, text: str = "") -> list[FreeOffer]:
    """List offers by product code or name, including past and future offers."""
    key = text.strip().upper()
    query = (
        select(FreeOffer)
        .join(FreeOffer.product)
        .options(joinedload(FreeOffer.product).joinedload(Product.company))
        .order_by(Product.name, Product.code, FreeOffer.starts_on, FreeOffer.id)
    )
    if key:
        query = query.where(
            or_(
                Product.code.contains(key, autoescape=True),
                Product.name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def offers_for_product(
    session: Session, product_id: int, on_date: dt.date
) -> list[FreeOffer]:
    """Return all matches, including both dates; never choose or combine offers."""
    _date(on_date, "offer lookup date")
    get_or_not_found(session, Product, product_id, "product")
    query = (
        select(FreeOffer)
        .where(
            FreeOffer.product_id == product_id,
            FreeOffer.starts_on <= on_date,
            FreeOffer.ends_on >= on_date,
        )
        .options(joinedload(FreeOffer.product).joinedload(Product.company))
        .order_by(FreeOffer.starts_on, FreeOffer.id)
    )
    return list(session.scalars(query))


def _fill(session: Session, offer: FreeOffer, details: OfferDetails) -> None:
    for value, label in (
        (details.qualifying_quantity, "qualifying quantity"),
        (details.free_quantity, "free quantity"),
    ):
        if type(value) is not int or value <= 0:
            raise InvalidInput(f"Enter a positive whole number for the {label}.")
    _date(details.starts_on, "offer start date")
    _date(details.ends_on, "offer end date")
    if details.ends_on < details.starts_on:
        raise InvalidInput("The offer end date cannot be before its start date.")
    offer.product = get_or_not_found(session, Product, details.product_id, "product")
    offer.qualifying_quantity = details.qualifying_quantity
    offer.free_quantity = details.free_quantity
    offer.starts_on = details.starts_on
    offer.ends_on = details.ends_on


def _date(value: dt.date, label: str) -> None:
    if type(value) is not dt.date:
        raise InvalidInput(f"Enter a valid {label}.")


def _log(session: Session, user: User, action: str, offer: FreeOffer) -> None:
    activity.log(
        session,
        user,
        "offers",
        action,
        f"offer {offer.id}, product {offer.product.code}: "
        f"{offer.qualifying_quantity} + {offer.free_quantity}, "
        f"{offer.starts_on} to {offer.ends_on}",
    )
