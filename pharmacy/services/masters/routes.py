"""Route master and customer route changes (WP04-B3, FR-MST-11/12)."""

from sqlalchemy import update
from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Customer, Route
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._code_name import CodeNameMaster
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.masters.parties import create_route, search_routes
from pharmacy.services.security import activity

__all__ = [
    "create_route",
    "delete_route",
    "move_customers_to_route",
    "next_route_code",
    "search_routes",
    "update_route",
]

_MASTER = CodeNameMaster(Route, "route", "routes", 10, 50, 9_999_999_999)


def next_route_code(session: Session) -> str:
    return _MASTER.next_code(session)


def update_route(session: Session, user: User, route_id: int, name: str) -> Route:
    """Change the route name, keeping its code fixed."""
    return _MASTER.update(session, user, route_id, name)


def delete_route(session: Session, user: User, route_id: int) -> None:
    """Delete only when no customer, bill or other record uses the route."""
    _MASTER.delete(session, user, route_id)


def move_customers_to_route(
    session: Session, user: User, from_route_id: int, to_route_id: int
) -> int:
    """Move every customer on the source route; return the number moved.

    Saved bills keep their own route and customer details. The move and its
    activity entry commit together.
    """
    with unit_of_work(session):
        source = get_or_not_found(session, Route, from_route_id, "source route")
        target = get_or_not_found(session, Route, to_route_id, "destination route")
        moved = 0
        if source.id != target.id:
            result = session.execute(
                update(Customer)
                .where(Customer.route_id == source.id)
                .values(route_id=target.id)
                .execution_options(synchronize_session="fetch")
            )
            moved = result.rowcount
        activity.log(
            session,
            user,
            "routes",
            "Move customers to route",
            f"route {source.code} to {target.code}: {moved} customers",
        )
    return moved
