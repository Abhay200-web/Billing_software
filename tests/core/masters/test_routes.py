"""WP04-B3 route CRUD and customer moves."""

import pytest
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Customer, Route
from pharmacy.services.masters import customers, routes


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


def test_route_master_create_search_update_delete(migrated_session, user):
    first = routes.create_route(migrated_session, user, " 1 ", " south ")
    second = routes.create_route(migrated_session, user, "2", "North")
    assert routes.next_route_code(migrated_session) == "3"
    assert routes.search_routes(migrated_session) == [second, first]
    assert routes.search_routes(migrated_session, " sou ") == [first]
    routes.update_route(migrated_session, user, first.id, " west ")
    assert (first.code, first.name) == ("1", "WEST")
    routes.delete_route(migrated_session, user, second.id)
    assert routes.search_routes(migrated_session, "2") == []


@pytest.mark.parametrize(
    "code,name", [("", "Name"), ("X" * 11, "Name"), ("1", ""), ("1", "X" * 51)]
)
def test_invalid_route_is_not_saved(migrated_session, user, code, name):
    with pytest.raises(InvalidInput):
        routes.create_route(migrated_session, user, code, name)
    assert routes.search_routes(migrated_session) == []


def test_duplicate_and_invalid_edit_preserve_route(migrated_session, user, logged):
    row = routes.create_route(migrated_session, user, " a ", "Original")
    before = logged()
    with pytest.raises(InvalidInput):
        routes.create_route(migrated_session, user, "A", "Duplicate")
    with pytest.raises(InvalidInput):
        routes.update_route(migrated_session, user, row.id, " ")
    assert row.name == "ORIGINAL"
    assert logged() == before


def test_move_changes_only_customers_route(migrated_session, migrated_engine, user):
    source = routes.create_route(migrated_session, user, "1", "South")
    target = routes.create_route(migrated_session, user, "2", "North")
    ids = []
    for code, route_id in [
        ("A", source.id),
        ("B", source.id),
        ("C", target.id),
        ("D", None),
    ]:
        row = customers.create_customer(
            migrated_session,
            user,
            code,
            customers.CustomerDetails(
                "Customer " + code,
                route_id=route_id,
                phone="0000000000",
                credit_limit="150.00",
            ),
        )
        ids.append(row.id)
    before = {key: columns(migrated_session.get(Customer, key)) for key in ids}
    source_id, target_id = source.id, target.id
    assert (
        routes.move_customers_to_route(migrated_session, user, source_id, target_id)
        == 2
    )
    with Session(migrated_engine) as reader:
        for key in ids:
            expected = before[key].copy()
            if expected["route_id"] == source_id:
                expected["route_id"] = target_id
            assert columns(reader.get(Customer, key)) == expected
        assert reader.get(Route, source_id).name == "SOUTH"
        assert reader.get(Route, target_id).name == "NORTH"


@pytest.mark.parametrize("source_exists", [False, True])
def test_unknown_route_rolls_back_move(migrated_session, user, source_exists, logged):
    route = routes.create_route(migrated_session, user, "1", "Route")
    customer = customers.create_customer(
        migrated_session,
        user,
        "1",
        customers.CustomerDetails("Customer", route_id=route.id),
    )
    before = logged()
    with pytest.raises(NotFound):
        routes.move_customers_to_route(
            migrated_session,
            user,
            route.id if source_exists else 999,
            999 if source_exists else route.id,
        )
    assert customer.route_id == route.id
    assert logged() == before


def test_in_use_route_cannot_be_deleted(migrated_session, user):
    route = routes.create_route(migrated_session, user, "1", "Route")
    customers.create_customer(
        migrated_session,
        user,
        "1",
        customers.CustomerDetails("Customer", route_id=route.id),
    )
    with pytest.raises(NotAllowed):
        routes.delete_route(migrated_session, user, route.id)


@pytest.mark.parametrize("operation", ["update", "delete", "move"])
def test_unknown_route_operations(migrated_session, user, operation):
    with pytest.raises(NotFound):
        if operation == "update":
            routes.update_route(migrated_session, user, 999, "Route")
        elif operation == "delete":
            routes.delete_route(migrated_session, user, 999)
        else:
            routes.move_customers_to_route(migrated_session, user, 999, 998)


def test_move_to_same_or_empty_route(migrated_session, user):
    source = routes.create_route(migrated_session, user, "1", "Source")
    target = routes.create_route(migrated_session, user, "2", "Target")
    assert (
        routes.move_customers_to_route(migrated_session, user, source.id, source.id)
        == 0
    )
    assert (
        routes.move_customers_to_route(migrated_session, user, source.id, target.id)
        == 0
    )


def test_move_logs_and_rolls_back_if_logging_fails(
    migrated_session, migrated_engine, user, monkeypatch, logged
):
    source = routes.create_route(migrated_session, user, "1", "Source")
    target = routes.create_route(migrated_session, user, "2", "Target")
    customer = customers.create_customer(
        migrated_session,
        user,
        "1",
        customers.CustomerDetails("Customer", route_id=source.id),
    )
    customer_id, source_id, target_id = customer.id, source.id, target.id
    routes.move_customers_to_route(migrated_session, user, source_id, target_id)
    assert logged()[-1][1:] == (
        "routes",
        "Move customers to route",
        "route 1 to 2: 1 customers",
    )
    before = logged()

    def fail(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(routes.activity, "log", fail)
    with pytest.raises(RuntimeError):
        routes.move_customers_to_route(migrated_session, user, target_id, source_id)
    with Session(migrated_engine) as reader:
        assert reader.get(Customer, customer_id).route_id == target_id
    assert logged() == before
