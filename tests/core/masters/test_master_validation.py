"""WP03-T1: missing master validation and persisted tax-lookup cases."""

from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotFound
from pharmacy.db.models.masters import Company, Division, Product, Tax
from pharmacy.services.masters import companies, products, taxes


@pytest.mark.parametrize("hsn", ["3006", "300610"])
def test_four_and_six_digit_hsn_codes_are_saved(
    migrated_session, migrated_engine, user, company, details, hsn
):
    item = products.create_product(
        migrated_session, user, company.id, "1", replace(details, hsn_code=hsn)
    )
    with Session(migrated_engine) as reader:
        assert reader.get(Product, item.id).hsn_code == hsn


@pytest.mark.parametrize("number", ["0", "10000", "-1", "AB"])
def test_invalid_item_number_does_not_create_product_or_log(
    migrated_session, user, company, details, logged, number
):
    before = logged()
    with pytest.raises(InvalidInput, match="item number"):
        products.create_product(migrated_session, user, company.id, number, details)
    assert products.search_products(migrated_session) == []
    assert logged() == before


@pytest.mark.parametrize("field", ["division_id", "content_id"])
def test_product_creation_rejects_missing_optional_references(
    migrated_session, user, company, details, logged, field
):
    before = logged()
    with pytest.raises(NotFound):
        products.create_product(
            migrated_session, user, company.id, "1", replace(details, **{field: 999})
        )
    assert products.search_products(migrated_session) == []
    assert logged() == before
    # A rejected save must not leave the requested item code occupied.
    saved = products.create_product(migrated_session, user, company.id, "1", details)
    assert saved.code == company.code + "0001"


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"name": "X" * 51},
        {"name": "Changed", "tax_id": 999},
        {"name": "Changed", "content_id": 999},
    ],
)
def test_rejected_product_edit_preserves_details_and_activity(
    migrated_session, migrated_engine, user, product, details, logged, changes
):
    product_id = product.id
    before = logged()
    original = (
        product.code,
        product.name,
        product.hsn_code,
        product.tax_id,
        product.company_id,
        product.content_id,
    )
    with pytest.raises((InvalidInput, NotFound)):
        products.update_product(
            migrated_session, user, product_id, replace(details, **changes)
        )
    with Session(migrated_engine) as reader:
        saved = reader.get(Product, product_id)
        assert (
            saved.code,
            saved.name,
            saved.hsn_code,
            saved.tax_id,
            saved.company_id,
            saved.content_id,
        ) == original
    assert logged() == before


@pytest.mark.parametrize(
    ("field", "limit"),
    [("name", 50), ("address", 150), ("phone", 30), ("ftp_folder", 15)],
)
def test_company_field_limits_accept_boundary_and_reject_overflow(
    migrated_session, migrated_engine, user, company, logged, field, limit
):
    company_id = company.id
    valid = replace(
        companies.CompanyDetails("Example", "EXAMPLE"), **{field: "X" * limit}
    )
    companies.update_company(migrated_session, user, company_id, valid)
    before = logged()
    with pytest.raises(InvalidInput, match=f"at most {limit}"):
        companies.update_company(
            migrated_session,
            user,
            company_id,
            replace(valid, **{field: "X" * (limit + 1)}),
        )
    with Session(migrated_engine) as reader:
        assert getattr(reader.get(Company, company_id), field) == "X" * limit
    assert logged() == before


@pytest.mark.parametrize(
    ("name", "folder"), [(" ", "NEW"), ("X" * 41, "NEW"), ("Changed", "X" * 16)]
)
def test_rejected_division_edit_preserves_name_folder_and_log(
    migrated_session, migrated_engine, user, company, logged, name, folder
):
    division = companies.add_division(
        migrated_session, user, company.id, 1, "General", "OLD"
    )
    division_id = division.id
    before = logged()
    with pytest.raises(InvalidInput):
        companies.update_division(migrated_session, user, division_id, name, folder)
    with Session(migrated_engine) as reader:
        saved = reader.get(Division, division_id)
        assert (saved.number, saved.name, saved.ftp_folder) == (1, "GENERAL", "OLD")
    assert logged() == before


def test_missing_division_edit_and_delete_create_no_activity(
    migrated_session, user, logged
):
    before = logged()
    with pytest.raises(NotFound, match="division"):
        companies.update_division(migrated_session, user, 999, "Name", "")
    with pytest.raises(NotFound, match="division"):
        companies.delete_division(migrated_session, user, 999)
    assert logged() == before


@pytest.mark.parametrize(
    ("name", "rate"), [(" ", "12"), ("X" * 41, "12"), ("Changed", "0.25")]
)
def test_rejected_tax_edit_preserves_name_rates_and_activity(
    migrated_session, migrated_engine, user, logged, name, rate
):
    tax = taxes.create_tax(migrated_session, user, "NEW", "Original", "12")
    tax_id = tax.id
    before = logged()
    with pytest.raises(InvalidInput):
        taxes.update_tax(migrated_session, user, tax_id, name, rate)
    with Session(migrated_engine) as reader:
        saved = reader.get(Tax, tax_id)
        assert (saved.code, saved.name) == ("NEW", "ORIGINAL")
        assert taxes.tax_for_code(reader, "new") == taxes.TaxRates(
            Decimal("6.00"), Decimal("6.00"), Decimal("12.00")
        )
    assert logged() == before


def test_new_and_updated_tax_rates_survive_new_sessions(
    migrated_session, migrated_engine, user
):
    tax = taxes.create_tax(migrated_session, user, "LOW", "Low rate", "0.02")
    with Session(migrated_engine) as reader:
        original = taxes.tax_for_code(reader, " low ")
        assert original == taxes.TaxRates(
            Decimal("0.01"), Decimal("0.01"), Decimal("0.02")
        )
    taxes.update_tax(migrated_session, user, tax.id, "New rate", "0.04")
    with Session(migrated_engine) as reader:
        assert taxes.tax_for_code(reader, "LOW") == taxes.TaxRates(
            Decimal("0.02"), Decimal("0.02"), Decimal("0.04")
        )
    # Callers can keep a rate snapshot; later edits must not mutate it.
    assert original.igst == Decimal("0.02")


def test_failed_company_delete_restores_company_and_divisions(
    migrated_session, migrated_engine, user, company, logged, monkeypatch
):
    company_id = company.id
    division = companies.add_division(migrated_session, user, company_id, 1, "General")
    division_id = division.id
    before = logged()

    def fail_log(*args, **kwargs):
        raise RuntimeError("activity unavailable")

    monkeypatch.setattr(companies.activity, "log", fail_log)
    with pytest.raises(RuntimeError, match="activity unavailable"):
        companies.delete_company(migrated_session, user, company_id)
    with Session(migrated_engine) as reader:
        assert reader.get(Company, company_id).code == "012"
        assert reader.get(Division, division_id).company_id == company_id
        assert list(reader.scalars(select(Division.name))) == ["GENERAL"]
    assert logged() == before
