"""WP03-B3: tax master (FR-MST-06)."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Tax
from pharmacy.services.masters.taxes import (
    TaxRates,
    create_tax,
    delete_tax,
    search_taxes,
    tax_for_code,
    update_tax,
)

STARTING_CODES = ["GST0", "GST5", "GST18"]


def rates(cgst: str, sgst: str, igst: str) -> TaxRates:
    return TaxRates(Decimal(cgst), Decimal(sgst), Decimal(igst))


def codes(session, text: str = "") -> list[str]:
    session.rollback()  # see only what was really saved
    return [tax.code for tax in search_taxes(session, text)]


def tax_id(session, code: str) -> int:
    return session.scalars(select(Tax.id).where(Tax.code == code)).one()


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("GST0", rates("0", "0", "0")),
        ("GST5", rates("2.5", "2.5", "5")),
        ("GST18", rates("9", "9", "18")),
        (" gst5 ", rates("2.5", "2.5", "5")),
    ],
)
def test_starting_rates(migrated_session, code, expected):
    assert tax_for_code(migrated_session, code) == expected


def test_rates_are_exact_decimals(migrated_session):
    found = tax_for_code(migrated_session, "GST5")
    assert [str(found.cgst), str(found.sgst), str(found.igst)] == [
        "2.50",
        "2.50",
        "5.00",
    ]


def test_unknown_code(migrated_session):
    with pytest.raises(NotFound, match="There is no tax code 'GST99'."):
        tax_for_code(migrated_session, "gst99")


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("12", rates("6", "6", "12")),
        (" 12.50 ", rates("6.25", "6.25", "12.5")),
        (28, rates("14", "14", "28")),
        (Decimal("0.5"), rates("0.25", "0.25", "0.5")),
        ("100", rates("50", "50", "100")),
    ],
)
def test_one_typed_rate_gives_all_three(migrated_session, user, typed, expected):
    create_tax(migrated_session, user, "new", "New rate", typed)
    migrated_session.expire_all()
    assert tax_for_code(migrated_session, "NEW") == expected


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ("", "as a number"),
        ("abc", "as a number"),
        ("5%", "as a number"),
        ("-1", "from 0 to 100"),
        ("100.02", "from 0 to 100"),
        ("NaN", "from 0 to 100"),
        ("Infinity", "from 0 to 100"),
        ("0.25", "equal CGST and SGST"),  # half is 0.125
        ("5.001", "equal CGST and SGST"),
    ],
)
def test_wrong_rate_is_rejected(migrated_session, user, typed, message):
    with pytest.raises(InvalidInput, match=message):
        create_tax(migrated_session, user, "new", "New rate", typed)
    assert codes(migrated_session) == STARTING_CODES


def test_float_is_never_accepted(migrated_session, user):
    with pytest.raises(TypeError, match="never float"):
        create_tax(migrated_session, user, "new", "New rate", 12.5)


def test_code_and_name_are_checked(migrated_session, user):
    for code, name, message in [
        (" ", "Name", "Enter the tax code."),
        ("NEW", " ", "Enter the tax name."),
        ("TOOBIG", "Name", "at most 5"),
    ]:
        with pytest.raises(InvalidInput, match=message):
            create_tax(migrated_session, user, code, name, "12")
    assert codes(migrated_session) == STARTING_CODES


def test_duplicate_code_is_rejected(migrated_session, user):
    with pytest.raises(InvalidInput, match="That tax code is already used."):
        create_tax(migrated_session, user, "gst5", "Again", "12")
    assert tax_for_code(migrated_session, "GST5").igst == 5


def test_two_codes_cannot_have_the_same_rate(migrated_session, user):
    with pytest.raises(InvalidInput, match="GST5 already has the rate 5.00%"):
        create_tax(migrated_session, user, "FIVE", "Five", "5.00")
    with pytest.raises(InvalidInput, match="GST18 already has the rate"):
        update_tax(
            migrated_session, user, tax_id(migrated_session, "GST5"), "GST 5%", "18"
        )
    migrated_session.expire_all()
    assert tax_for_code(migrated_session, "GST5").igst == 5


def test_update_changes_name_and_rate_but_not_the_code(migrated_session, user):
    tax = update_tax(
        migrated_session, user, tax_id(migrated_session, "GST5"), "Reduced", "6"
    )
    migrated_session.expire_all()
    assert (tax.code, tax.name) == ("GST5", "REDUCED")
    assert tax_for_code(migrated_session, "GST5") == rates("3", "3", "6")


def test_name_can_change_while_the_rate_stays(migrated_session, user):
    tax = update_tax(
        migrated_session, user, tax_id(migrated_session, "GST5"), "Reduced", "5"
    )
    assert (tax.name, tax.igst_rate) == ("REDUCED", 5)


def test_search_lists_the_lowest_rate_first(migrated_session, user):
    create_tax(migrated_session, user, "A12", "Old rate", "12")
    assert codes(migrated_session) == ["GST0", "GST5", "A12", "GST18"]
    assert codes(migrated_session, "old") == ["A12"]
    assert codes(migrated_session, "gst5") == ["GST5"]
    assert codes(migrated_session, "none") == []


def test_unused_tax_is_deleted(migrated_session, user):
    delete_tax(migrated_session, user, tax_id(migrated_session, "GST18"))
    assert codes(migrated_session) == ["GST0", "GST5"]


def test_tax_in_use_cannot_be_deleted(migrated_session, user, product_stand_in):
    used = tax_id(migrated_session, "GST5")
    product_stand_in(tax_id=used)
    with pytest.raises(NotAllowed, match="cannot be deleted"):
        delete_tax(migrated_session, user, used)
    assert codes(migrated_session) == STARTING_CODES


def test_unknown_tax(migrated_session, user):
    with pytest.raises(NotFound, match="That tax code was not found."):
        update_tax(migrated_session, user, 99, "Name", "12")
    with pytest.raises(NotFound):
        delete_tax(migrated_session, user, 99)


def test_every_change_is_logged_with_old_and_new_rate(migrated_session, user, logged):
    tax = create_tax(migrated_session, user, "NEW", "New rate", "12")
    update_tax(migrated_session, user, tax.id, "Renamed", "12")
    update_tax(migrated_session, user, tax.id, "Renamed", "14")
    delete_tax(migrated_session, user, tax.id)
    assert logged() == [
        ("cashier", "taxes", "Create tax", "tax: NEW NEW RATE; rate: 12.00%"),
        ("cashier", "taxes", "Update tax", "tax: NEW RENAMED; rate: 12.00%"),
        (
            "cashier",
            "taxes",
            "Update tax",
            "tax: NEW RENAMED; rate: 12.00% changed to 14.00%",
        ),
        ("cashier", "taxes", "Delete tax", "tax: NEW RENAMED; rate: 14.00%"),
    ]
