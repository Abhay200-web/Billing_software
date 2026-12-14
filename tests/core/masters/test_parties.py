"""WP04-B2: supplier, salesman, doctor, bank and account masters."""

from dataclasses import replace

import pytest

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.services.masters import accounts, customers, parties, suppliers
from pharmacy.services.masters.suppliers import SupplierDetails

GSTIN = "32ABCDE1234F1Z5"


def test_supplier_create_search_update_and_delete(migrated_session, user, logged):
    assert suppliers.next_supplier_code(migrated_session) == "1"
    row = suppliers.create_supplier(
        migrated_session,
        user,
        " 007 ",
        SupplierDetails("Metro Surgicals", phone="0471 000000", gstin=GSTIN),
    )
    assert (row.code, row.name, row.gstin) == ("7", "METRO SURGICALS", GSTIN)
    assert suppliers.supplier_warnings(row) == ()
    assert suppliers.next_supplier_code(migrated_session) == "8"
    assert suppliers.search_suppliers(migrated_session, "metro") == [row]

    suppliers.update_supplier(
        migrated_session, user, row.id, SupplierDetails("Metro", gstin="32ABC")
    )
    assert (row.code, row.name, row.phone) == ("7", "METRO", "")
    assert suppliers.supplier_warnings(row)  # warned, but saved (as for customers)

    suppliers.delete_supplier(migrated_session, user, row.id)
    assert suppliers.search_suppliers(migrated_session) == []
    assert [entry[2] for entry in logged()] == [
        "Create supplier",
        "Update supplier",
        "Delete supplier",
    ]


@pytest.mark.parametrize(
    ("code", "name", "message"),
    [
        ("A1", "New", "must be a number"),
        ("1", "New", "already used"),
        ("2", " ", "Enter the supplier name"),
    ],
)
def test_wrong_supplier_details_are_refused(
    migrated_session, user, code, name, message
):
    suppliers.create_supplier(migrated_session, user, "1", SupplierDetails("First"))
    with pytest.raises(InvalidInput, match=message):
        suppliers.create_supplier(migrated_session, user, code, SupplierDetails(name))


@pytest.mark.parametrize(
    "field",
    ["name", "address_line_1", "address_line_2", "address_line_3", "phone"],
)
def test_too_long_supplier_details_are_refused(migrated_session, user, field):
    details = replace(SupplierDetails("Metro"), **{field: "X" * 51})

    with pytest.raises(InvalidInput, match="at most 50"):
        suppliers.create_supplier(migrated_session, user, "1", details)

    assert suppliers.search_suppliers(migrated_session) == []


def test_too_long_salesman_area_is_refused(migrated_session, user):
    with pytest.raises(InvalidInput, match="at most 50"):
        parties.create_salesman(migrated_session, user, "1", "Ravi", "X" * 51)

    assert parties.search_salesmen(migrated_session) == []


def test_salesman_area_is_saved_and_changed(migrated_session, user):
    row = parties.create_salesman(migrated_session, user, "1", "Ravi", "north town")
    assert row.area == "NORTH TOWN"
    parties.update_salesman(migrated_session, user, row.id, "Ravi K", "south town")
    assert (row.code, row.name, row.area) == ("1", "RAVI K", "SOUTH TOWN")


@pytest.mark.parametrize(
    ("create", "delete", "field"),
    [
        (parties.create_salesman, parties.delete_salesman, "salesman_id"),
        (parties.create_doctor, parties.delete_doctor, "doctor_id"),
    ],
)
def test_salesman_or_doctor_in_use_cannot_be_deleted(
    migrated_session, user, create, delete, field
):
    row = create(migrated_session, user, "1", "Used")
    spare = create(migrated_session, user, "2", "Spare")
    details = customers.CustomerDetails("Customer", **{field: row.id})
    customers.create_customer(migrated_session, user, "1", details)
    with pytest.raises(NotAllowed, match="used by other records"):
        delete(migrated_session, user, row.id)
    delete(migrated_session, user, spare.id)


def test_doctor_name_can_be_changed(migrated_session, user):
    row = parties.create_doctor(migrated_session, user, "1", "Meena")
    assert parties.update_doctor(migrated_session, user, row.id, "Dr Meena").code == "1"
    assert parties.search_doctors(migrated_session, "dr ")[0].name == "DR MEENA"


def test_bank_code_and_name_cannot_be_repeated(migrated_session, user):
    bank = accounts.create_account(migrated_session, user, "1", "State Bank")
    other = accounts.create_account(migrated_session, user, "2", "Federal Bank")
    with pytest.raises(InvalidInput, match="code is already used"):
        accounts.create_account(migrated_session, user, "1", "Another")
    with pytest.raises(InvalidInput, match="name is already used"):
        accounts.create_account(migrated_session, user, "3", " state bank ")
    with pytest.raises(InvalidInput, match="name is already used"):
        accounts.update_account(migrated_session, user, other.id, "State Bank")
    with pytest.raises(InvalidInput, match="at most 8"):
        accounts.create_account(migrated_session, user, "123456789", "Long")
    # Saving a bank under its own name is not a repeat.
    accounts.update_account(migrated_session, user, bank.id, "State Bank")
    accounts.delete_account(migrated_session, user, other.id)
    assert accounts.search_accounts(migrated_session) == [bank]
