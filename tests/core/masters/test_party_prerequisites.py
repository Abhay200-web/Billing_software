"""Approved minimal WP04-B1 lookup dependencies, not the full WP04-B2/B3 tasks."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.services.masters import customers, parties

LOOKUPS = [
    (parties.create_route, parties.search_routes, "route_id"),
    (parties.create_salesman, parties.search_salesmen, "salesman_id"),
    (parties.create_doctor, parties.search_doctors, "doctor_id"),
]


@pytest.mark.parametrize("create,search,field", LOOKUPS)
def test_lookup_code_name_persistence_duplicates_and_search(
    migrated_session, migrated_engine, user, logged, create, search, field
):
    row = create(migrated_session, user, " abcdef1234 ", " Zeta ")
    create(migrated_session, user, "2", "Alpha")
    before = logged()
    with pytest.raises(InvalidInput, match="already used"):
        create(migrated_session, user, "ABCDEF1234", "Duplicate")
    assert logged() == before
    with Session(migrated_engine) as reader:
        assert [(r.code, r.name) for r in search(reader)] == [
            ("2", "ALPHA"),
            ("ABCDEF1234", "ZETA"),
        ]
        assert search(reader, " zet ")[0].id == row.id


@pytest.mark.parametrize("create,search,field", LOOKUPS)
def test_required_lookup_code_and_name_are_validated(
    migrated_session, user, logged, create, search, field
):
    before = logged()
    for code, name in [("", "Name"), ("1", " "), ("X" * 11, "Name"), ("1", "X" * 51)]:
        with pytest.raises(InvalidInput):
            create(migrated_session, user, code, name)
    assert search(migrated_session) == []
    assert logged() == before


@pytest.mark.parametrize("create,search,field", LOOKUPS)
def test_customer_foreign_key_prevents_lookup_deletion(
    migrated_session, migrated_engine, user, create, search, field
):
    row = create(migrated_session, user, "1", "Example")
    customers.create_customer(
        migrated_session,
        user,
        "1",
        customers.CustomerDetails("Example Customer", **{field: row.id}),
    )
    with Session(migrated_engine) as writer:
        writer.delete(writer.get(type(row), row.id))
        with pytest.raises(IntegrityError):
            writer.commit()
    assert len(search(migrated_session)) == 1
