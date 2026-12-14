"""WP04-B1: customer identity, warning-only GSTIN checks and safe saves."""

from dataclasses import asdict, replace
from decimal import Decimal

import pytest
from sqlalchemy import Column, ForeignKey, Integer, Table, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.base import Base
from pharmacy.db.models.masters import Customer
from pharmacy.services.masters import customers, parties


@pytest.fixture
def customer(migrated_session, user):
    return customers.create_customer(
        migrated_session, user, " c1 ", customers.CustomerDetails(" Example Customer ")
    )


def test_all_details_and_links_survive_new_session(
    migrated_session, migrated_engine, user
):
    route = parties.create_route(migrated_session, user, "R1", "North")
    salesman = parties.create_salesman(migrated_session, user, "S1", "Sales Team")
    doctor = parties.create_doctor(migrated_session, user, "D1", "Example Doctor")
    details = customers.CustomerDetails(
        name=" Example Customer ",
        address_line_1="1 Test Road",
        address_line_2="Area Two",
        address_line_3="Area Three",
        place="Test Town",
        area="North",
        pincode="000000",
        phone="0000000000",
        email=" Example@invalid.test ",
        gstin="x" * 15,
        drug_licence_1="A" * 25,
        drug_licence_2="B" * 25,
        cst_number="CST1",
        kgst_number="KGST1",
        credit_limit="1235.145",
        credit_days=30,
        route_id=route.id,
        salesman_id=salesman.id,
        doctor_id=doctor.id,
    )
    row = customers.create_customer(migrated_session, user, "c1", details)
    with Session(migrated_engine) as reader:
        saved = reader.get(Customer, row.id)
        for key, value in asdict(details).items():
            if key == "credit_limit":
                assert saved.credit_limit == Decimal("1235.15")
            elif isinstance(value, str):
                assert getattr(saved, key) == (
                    value.strip() if key == "email" else value.strip().upper()
                )
            else:
                assert getattr(saved, key) == value
        assert saved.route.name == "NORTH"
        assert saved.salesman.name == "SALES TEAM"
        assert saved.doctor.name == "EXAMPLE DOCTOR"
        assert customers.customer_warnings(saved) == ()


@pytest.mark.parametrize("gstin", ["", " ", "X" * 14, "X" * 16, "X" * 100])
def test_invalid_gstin_is_saved_with_warning(migrated_session, user, gstin):
    row = customers.create_customer(
        migrated_session, user, "1", customers.CustomerDetails("Example", gstin=gstin)
    )
    migrated_session.expire_all()
    assert row.gstin == gstin.strip()
    assert customers.customer_warnings(row)
    customers.update_customer(
        migrated_session,
        user,
        row.id,
        customers.CustomerDetails("Example", gstin="X" * 15),
    )
    assert customers.customer_warnings(row) == ()


@pytest.mark.parametrize("code", ["c1", " C1 "])
def test_duplicate_code_is_rejected_without_extra_activity(
    migrated_session, user, customer, logged, code
):
    before = logged()
    with pytest.raises(InvalidInput, match="already used"):
        customers.create_customer(
            migrated_session, user, code, customers.CustomerDetails("Other")
        )
    assert len(customers.search_customers(migrated_session)) == 1
    assert logged() == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", " "),
        ("name", "X" * 51),
        ("address_line_1", "X" * 51),
        ("drug_licence_1", "X" * 26),
        ("drug_licence_2", "X" * 26),
        ("place", "X" * 51),
        ("area", "X" * 51),
        ("pincode", "X" * 16),
        ("phone", "X" * 51),
        ("cst_number", "X" * 26),
        ("kgst_number", "X" * 26),
        ("credit_days", 10000),
        ("salesman_id", 0),
        ("email", "X" * 36),
        ("credit_limit", "-1"),
        ("credit_limit", "10000000000"),
        ("credit_limit", float("1.25")),
        ("credit_limit", True),
        ("credit_limit", "NaN"),
        ("credit_days", "30"),
        ("credit_days", -1),
        ("route_id", True),
    ],
)
def test_rejected_update_preserves_customer_and_log(
    migrated_session, migrated_engine, user, customer, logged, field, value
):
    customer_id = customer.id
    before = logged()
    details = replace(customers.CustomerDetails("Changed"), **{field: value})
    with pytest.raises(InvalidInput):
        customers.update_customer(migrated_session, user, customer_id, details)
    with Session(migrated_engine) as reader:
        saved = reader.get(Customer, customer_id)
        assert (saved.code, saved.name, saved.credit_limit, saved.route_id) == (
            "C1",
            "EXAMPLE CUSTOMER",
            Decimal("0.00"),
            None,
        )
    assert logged() == before


@pytest.mark.parametrize("field", ["route_id", "salesman_id", "doctor_id"])
def test_nonexistent_links_are_rejected(migrated_session, user, field):
    with pytest.raises(NotFound):
        customers.create_customer(
            migrated_session,
            user,
            "1",
            replace(customers.CustomerDetails("Example"), **{field: 999}),
        )
    assert customers.search_customers(migrated_session) == []


@pytest.mark.parametrize("code", [" ", "X" * 11])
def test_invalid_customer_code(migrated_session, user, code):
    with pytest.raises(InvalidInput):
        customers.create_customer(
            migrated_session, user, code, customers.CustomerDetails("Example")
        )


def test_search_sort_literal_wildcards_and_code_lookup(
    migrated_session, user, customer
):
    other = customers.create_customer(
        migrated_session, user, "2", customers.CustomerDetails("Alpha 50%")
    )
    assert [row.code for row in customers.search_customers(migrated_session)] == [
        "2",
        "C1",
    ]
    assert customers.search_customers(migrated_session, "%") == [other]
    assert customers.search_customers(migrated_session, "c1") == [customer]
    assert customers.search_customers(migrated_session, "nobody") == []
    assert customers.search_customers(migrated_session, " example ") == [customer]
    assert customers.customer_for_code(migrated_session, " c1 ").id == customer.id
    assert customers.next_customer_code(migrated_session) == "3"
    with pytest.raises(NotFound):
        customers.customer_for_code(migrated_session, "missing")


def test_update_keeps_code_and_can_clear_links(migrated_session, user, customer):
    route = parties.create_route(migrated_session, user, "R", "Route")
    customers.update_customer(
        migrated_session,
        user,
        customer.id,
        customers.CustomerDetails("Changed", route_id=route.id),
    )
    migrated_session.expire_all()
    assert customer.route.id == route.id
    customers.update_customer(
        migrated_session, user, customer.id, customers.CustomerDetails("Changed again")
    )
    migrated_session.expire_all()
    assert customer.route is None
    assert customer.code == "C1"


def test_changes_are_logged_and_unused_customer_can_be_deleted(
    migrated_session, user, customer, logged
):
    customers.update_customer(
        migrated_session, user, customer.id, customers.CustomerDetails("Changed")
    )
    customers.delete_customer(migrated_session, user, customer.id)
    assert customers.search_customers(migrated_session) == []
    assert [entry[2] for entry in logged()] == [
        "Create customer",
        "Update customer",
        "Delete customer",
    ]


def test_customer_in_use_cannot_be_deleted(
    migrated_session, migrated_engine, user, customer
):
    table = Table(
        "customer_reference",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("customer_id", ForeignKey("customers.id")),
    )
    table.create(migrated_engine)
    try:
        with migrated_engine.begin() as connection:
            connection.execute(insert(table).values(customer_id=customer.id))
        with pytest.raises(NotAllowed):
            customers.delete_customer(migrated_session, user, customer.id)
        assert customers.customer_for_code(migrated_session, "C1").id == customer.id
    finally:
        migrated_session.rollback()
        table.drop(migrated_engine)
        Base.metadata.remove(table)


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_logging_failure_rolls_back_customer_changes(
    migrated_session, user, customer, monkeypatch, operation
):
    customer_id = customer.id

    def fail(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(customers.activity, "log", fail)
    with pytest.raises(RuntimeError):
        if operation == "create":
            customers.create_customer(
                migrated_session, user, "2", customers.CustomerDetails("New")
            )
        elif operation == "update":
            customers.update_customer(
                migrated_session, user, customer_id, customers.CustomerDetails("New")
            )
        else:
            customers.delete_customer(migrated_session, user, customer_id)
    migrated_session.expire_all()
    assert [
        (row.code, row.name) for row in customers.search_customers(migrated_session)
    ] == [("C1", "EXAMPLE CUSTOMER")]


def test_database_prevents_duplicate_customer_codes(
    migrated_session, migrated_engine, customer
):
    with Session(migrated_engine) as writer:
        writer.add(Customer(code="C1", name="Other"))
        with pytest.raises(IntegrityError):
            writer.commit()


def test_unknown_customer_update_and_delete(migrated_session, user):
    with pytest.raises(NotFound):
        customers.update_customer(
            migrated_session, user, 999, customers.CustomerDetails("Example")
        )
    with pytest.raises(NotFound):
        customers.delete_customer(migrated_session, user, 999)
