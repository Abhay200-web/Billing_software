"""WP03-B2: companies and divisions (FR-MST-02, FR-MST-03)."""

import pytest
from sqlalchemy import func, select

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Company, Division
from pharmacy.services.masters.companies import (
    CompanyDetails,
    add_division,
    create_company,
    delete_company,
    delete_division,
    list_divisions,
    next_company_code,
    search_companies,
    update_company,
    update_division,
)

DETAILS = CompanyDetails(name="Sample Pharma", short_name="SAMP")


@pytest.fixture
def company(migrated_session, user) -> Company:
    return create_company(migrated_session, user, "1", DETAILS)


def count(session, model) -> int:
    session.rollback()
    return session.scalar(select(func.count()).select_from(model))


def test_company_is_saved_with_every_field(migrated_session, user):
    details = CompanyDetails(
        name=" Sample Pharma ",
        short_name="samp",
        place="Test Town",
        address="1 Test Road",
        phone="0000 000000",
        account_code="Acc1",
        group_code="a",
        ftp_folder="sample",
    )
    company_id = create_company(migrated_session, user, "7", details).id
    migrated_session.expire_all()

    saved = migrated_session.get(Company, company_id)
    assert saved.code == "007"
    assert saved.name == "SAMPLE PHARMA"
    assert saved.short_name == "SAMP"
    assert saved.place == "TEST TOWN"
    assert saved.address == "1 TEST ROAD"
    assert saved.phone == "0000 000000"
    assert saved.account_code == "Acc1"  # the legacy form keeps it as typed
    assert saved.group_code == "A"
    assert saved.ftp_folder == "SAMPLE"


@pytest.mark.parametrize("code", ["", "0", "1000", "-1", "1.5", "AB", "²"])
def test_company_code_must_be_1_to_999(migrated_session, user, code):
    with pytest.raises(InvalidInput, match="company code"):
        create_company(migrated_session, user, code, DETAILS)
    assert count(migrated_session, Company) == 0


@pytest.mark.parametrize("code", ["1", "01", "001", " 1 "])
def test_duplicate_company_code_is_rejected(migrated_session, user, company, code):
    with pytest.raises(InvalidInput, match="already used"):
        create_company(migrated_session, user, code, DETAILS)
    assert count(migrated_session, Company) == 1


@pytest.mark.parametrize(
    ("details", "message"),
    [
        (CompanyDetails(name=" ", short_name="SAMP"), "Enter the company name."),
        (CompanyDetails(name="Sample", short_name=" "), "Enter the short name."),
        (CompanyDetails(name="Sample", short_name="TOOLONGX"), "at most 7"),
    ],
)
def test_name_and_short_name_are_checked(migrated_session, user, details, message):
    with pytest.raises(InvalidInput, match=message):
        create_company(migrated_session, user, "1", details)


def test_next_company_code(migrated_session, user):
    assert next_company_code(migrated_session) == "001"
    create_company(migrated_session, user, "12", DETAILS)
    assert next_company_code(migrated_session) == "013"


def test_update_replaces_the_details_but_not_the_code(migrated_session, user, company):
    new = CompanyDetails(name="New Name", short_name="NEW")
    update_company(migrated_session, user, company.id, new)
    migrated_session.expire_all()
    assert (company.code, company.name, company.short_name) == (
        "001",
        "NEW NAME",
        "NEW",
    )


def test_failed_update_changes_nothing(migrated_session, user, company, logged):
    with pytest.raises(InvalidInput):
        update_company(
            migrated_session, user, company.id, CompanyDetails("Other", short_name="")
        )
    migrated_session.expire_all()
    assert company.name == "SAMPLE PHARMA"
    assert [entry[2] for entry in logged()] == ["Create company"]


def test_unknown_company(migrated_session, user):
    with pytest.raises(NotFound, match="That company was not found."):
        update_company(migrated_session, user, 99, DETAILS)
    with pytest.raises(NotFound):
        delete_company(migrated_session, user, 99)
    with pytest.raises(NotFound):
        add_division(migrated_session, user, 99, 1, "General")


def test_search_by_code_name_or_short_name_sorted_by_name(migrated_session, user):
    for code, name, short in [("1", "Zeta", "ZET"), ("2", "Alpha 50%", "ALP")]:
        create_company(migrated_session, user, code, CompanyDetails(name, short))

    def found(text: str = "") -> list[str]:
        return [company.code for company in search_companies(migrated_session, text)]

    assert found() == ["002", "001"]
    assert found(" zet ") == ["001"]
    assert found("002") == ["002"]
    assert found("alp") == ["002"]
    assert found("%") == ["002"]  # an ordinary character, not "match anything"
    assert found("none") == []


def test_deleting_an_unused_company_deletes_its_divisions(
    migrated_session, user, company
):
    add_division(migrated_session, user, company.id, 1, "General")
    delete_company(migrated_session, user, company.id)
    assert count(migrated_session, Company) == 0
    assert count(migrated_session, Division) == 0


def test_company_in_use_cannot_be_deleted(
    migrated_session, user, company, product_stand_in
):
    add_division(migrated_session, user, company.id, 1, "General")
    product_stand_in(company_id=company.id)
    with pytest.raises(NotAllowed, match="cannot be deleted"):
        delete_company(migrated_session, user, company.id)
    assert count(migrated_session, Company) == 1
    assert count(migrated_session, Division) == 1


def test_company_with_a_division_in_use_cannot_be_deleted(
    migrated_session, user, company, product_stand_in
):
    division = add_division(migrated_session, user, company.id, 1, "General")
    product_stand_in(division_id=division.id)
    with pytest.raises(NotAllowed, match="This company"):
        delete_company(migrated_session, user, company.id)
    assert count(migrated_session, Division) == 1


def test_divisions_are_listed_by_name(migrated_session, user, company):
    other = create_company(migrated_session, user, "2", DETAILS)
    add_division(migrated_session, user, company.id, 1, "surgical", "surg")
    add_division(migrated_session, user, company.id, 39, "general")
    add_division(migrated_session, user, other.id, 1, "other")  # same number is fine

    divisions = list_divisions(migrated_session, company.id)
    assert [(d.number, d.name, d.ftp_folder) for d in divisions] == [
        (39, "GENERAL", ""),
        (1, "SURGICAL", "SURG"),
    ]


@pytest.mark.parametrize("number", [0, 40, -1])
def test_division_number_must_be_1_to_39(migrated_session, user, company, number):
    with pytest.raises(InvalidInput, match="from 1 to 39"):
        add_division(migrated_session, user, company.id, number, "General")


def test_duplicate_division_number_is_rejected(migrated_session, user, company):
    add_division(migrated_session, user, company.id, 1, "General")
    with pytest.raises(InvalidInput, match="already used in this company"):
        add_division(migrated_session, user, company.id, 1, "Other")
    assert count(migrated_session, Division) == 1


def test_division_needs_a_name(migrated_session, user, company):
    with pytest.raises(InvalidInput, match="Enter the division name."):
        add_division(migrated_session, user, company.id, 1, " ")


def test_division_can_be_updated_and_deleted(migrated_session, user, company):
    division = add_division(migrated_session, user, company.id, 1, "General")
    update_division(migrated_session, user, division.id, "Surgical", "surg")
    migrated_session.expire_all()
    assert (division.number, division.name) == (1, "SURGICAL")
    assert division.ftp_folder == "SURG"

    delete_division(migrated_session, user, division.id)
    assert list_divisions(migrated_session, company.id) == []
    assert count(migrated_session, Company) == 1


def test_deleted_division_number_can_be_used_again(migrated_session, user, company):
    division = add_division(migrated_session, user, company.id, 1, "General")
    delete_division(migrated_session, user, division.id)
    assert company.divisions == []
    add_division(migrated_session, user, company.id, 1, "Surgical")
    assert [d.name for d in list_divisions(migrated_session, company.id)] == [
        "SURGICAL"
    ]


def test_division_in_use_cannot_be_deleted(
    migrated_session, user, company, product_stand_in
):
    division = add_division(migrated_session, user, company.id, 1, "General")
    product_stand_in(division_id=division.id)
    with pytest.raises(NotAllowed, match="This division"):
        delete_division(migrated_session, user, division.id)
    assert count(migrated_session, Division) == 1


def test_every_change_is_logged(migrated_session, user, company, logged):
    update_company(migrated_session, user, company.id, DETAILS)
    division = add_division(migrated_session, user, company.id, 1, "General")
    update_division(migrated_session, user, division.id, "Surgical", "")
    delete_division(migrated_session, user, division.id)
    delete_company(migrated_session, user, company.id)

    about = "company: 001 SAMPLE PHARMA"
    assert logged() == [
        ("cashier", "companies", "Create company", about),
        ("cashier", "companies", "Update company", about),
        ("cashier", "companies", "Create division", f"{about}; division: 1 GENERAL"),
        ("cashier", "companies", "Update division", f"{about}; division: 1 SURGICAL"),
        ("cashier", "companies", "Delete division", f"{about}; division: 1 SURGICAL"),
        ("cashier", "companies", "Delete company", about),
    ]
