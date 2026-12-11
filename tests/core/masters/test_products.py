"""WP03-B1: products (FR-MST-01)."""

from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Company, Product, Tax
from pharmacy.services.masters.categories import create_category
from pharmacy.services.masters.companies import (
    CompanyDetails,
    add_division,
    create_company,
    delete_company,
)
from pharmacy.services.masters.contents import create_content
from pharmacy.services.masters.products import (
    ProductDetails,
    ProductPrices,
    create_product,
    delete_product,
    next_item_number,
    product_for_code,
    search_products,
    set_latest_prices,
    update_product,
)


@pytest.fixture
def company(migrated_session, user) -> Company:
    return create_company(
        migrated_session, user, "12", CompanyDetails("Sample Pharma", "SAMPLES")
    )


def tax_id(session, code: str) -> int:
    return session.scalars(select(Tax.id).where(Tax.code == code)).one()


@pytest.fixture
def details(migrated_session) -> ProductDetails:
    """The least a product needs."""
    return ProductDetails(
        name="Test Suture", tax_id=tax_id(migrated_session, "GST5"), hsn_code="30061010"
    )


@pytest.fixture
def product(migrated_session, user, company, details) -> Product:
    return create_product(migrated_session, user, company.id, "5", details)


def prices(**changes) -> ProductPrices:
    return replace(ProductPrices(*[Decimal("10.50")] * 4), **changes)


def test_product_with_only_the_required_fields(migrated_session, product):
    migrated_session.expire_all()
    assert product.code == "0120005"  # company code + item number
    assert (product.name, product.hsn_code) == ("TEST SUTURE", "30061010")
    assert (product.company.code, product.tax.code) == ("012", "GST5")
    assert product.mfr == "SAMPL"  # the company's short name, cut to 5
    assert (product.strip_size, product.reorder_level) == (1, 0)
    assert product.no_expiry is False
    assert product.mrp == product.purchase_rate == product.sales_rate == 0
    assert product.ptr == 0


def test_product_with_every_field(migrated_session, user, company, details):
    division = add_division(migrated_session, user, company.id, 1, "General")
    category = create_category(migrated_session, user, "1", "Surgical")
    content = create_content(migrated_session, user, "1", "Polyamide")
    full = replace(
        details,
        mfr="ab1",
        packing="12 nos",
        strip_size=12,
        division_id=division.id,
        category_id=category.id,
        content_id=content.id,
        rack_no="a-3",
        reorder_level=20,
        no_expiry=True,
        company_own_code="x99",
    )
    product = create_product(migrated_session, user, company.id, "1", full)
    migrated_session.expire_all()
    assert (product.mfr, product.packing, product.strip_size) == ("AB1", "12 NOS", 12)
    assert product.division_id == division.id
    assert (product.category_id, product.content_id) == (category.id, content.id)
    assert (product.rack_no, product.reorder_level) == ("A-3", 20)
    assert product.no_expiry is True
    assert product.company_own_code == "X99"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"name": " "}, "Enter the product name."),
        ({"hsn_code": ""}, "Enter the HSN code."),
        ({"hsn_code": "30061"}, "4, 6 or 8 digits"),
        ({"hsn_code": "3006A010"}, "4, 6 or 8 digits"),
        ({"tax_id": 99}, "That tax code was not found."),
        ({"category_id": 99}, "That category was not found."),
        ({"strip_size": 0}, "strip size"),
        ({"reorder_level": -1}, "reorder level"),
    ],
)
def test_wrong_details_are_rejected(
    migrated_session, user, company, details, change, message
):
    with pytest.raises((InvalidInput, NotFound), match=message):
        create_product(
            migrated_session, user, company.id, "1", replace(details, **change)
        )
    assert search_products(migrated_session) == []


def test_division_must_belong_to_the_products_company(
    migrated_session, user, company, details
):
    other = create_company(migrated_session, user, "13", CompanyDetails("Other", "OTH"))
    division = add_division(migrated_session, user, other.id, 1, "General")
    with pytest.raises(InvalidInput, match="belongs to another company"):
        create_product(
            migrated_session,
            user,
            company.id,
            "1",
            replace(details, division_id=division.id),
        )


def test_duplicate_code_is_rejected_but_same_name_is_allowed(
    migrated_session, user, company, product, details
):
    with pytest.raises(InvalidInput, match="already used"):
        create_product(migrated_session, user, company.id, "0005", details)
    create_product(migrated_session, user, company.id, "6", details)
    assert len(search_products(migrated_session, "test suture")) == 2


def test_next_item_number_is_counted_per_company(
    migrated_session, user, company, product
):
    other = create_company(migrated_session, user, "13", CompanyDetails("Other", "OTH"))
    assert next_item_number(migrated_session, company.id) == "0006"
    assert next_item_number(migrated_session, other.id) == "0001"


def test_update_keeps_code_company_and_prices(migrated_session, user, product, details):
    set_latest_prices(product, prices())
    changed = replace(details, name="New", tax_id=tax_id(migrated_session, "GST18"))
    update_product(migrated_session, user, product.id, changed)
    assert (product.name, product.tax.code) == ("NEW", "GST18")
    assert (product.code, product.company.code) == ("0120005", "012")
    assert product.mrp == Decimal("10.50")


def test_search_by_code_name_and_company(migrated_session, user, product, details):
    other = create_company(migrated_session, user, "13", CompanyDetails("Other", "OTH"))
    gauze = replace(details, name="Gauze")
    create_product(migrated_session, user, other.id, "1", gauze)

    def found(*args) -> list[str]:
        return [row.name for row in search_products(migrated_session, *args)]

    assert found() == ["GAUZE", "TEST SUTURE"]
    assert found("sut") == ["TEST SUTURE"]
    assert found("0130") == ["GAUZE"]
    assert found("", other.id) == ["GAUZE"]


def test_product_for_code(migrated_session, product):
    assert product_for_code(migrated_session, " 0120005 ") is product
    with pytest.raises(NotFound, match="no product with the code '9999999'"):
        product_for_code(migrated_session, "9999999")


def test_product_in_use_cannot_be_deleted(
    migrated_session, user, product, product_stand_in
):
    product_stand_in(product_id=product.id)
    with pytest.raises(NotAllowed, match="This product is used"):
        delete_product(migrated_session, user, product.id)


def test_company_with_products_cannot_be_deleted(
    migrated_session, user, company, product
):
    with pytest.raises(NotAllowed, match="This company is used"):
        delete_company(migrated_session, user, company.id)
    delete_product(migrated_session, user, product.id)
    delete_company(migrated_session, user, company.id)


def test_latest_prices_are_exact_and_undone_with_the_purchase(
    migrated_session, product
):
    set_latest_prices(product, prices(mrp=Decimal(822), ptr=Decimal("493.20")))
    migrated_session.commit()
    set_latest_prices(product, prices(mrp=Decimal(900)))
    migrated_session.rollback()
    assert (str(product.mrp), str(product.ptr)) == ("822.00", "493.20")


def test_wrong_price_is_refused_and_changes_nothing(product):
    with pytest.raises(InvalidInput, match="at most 2 decimals"):
        set_latest_prices(product, prices(ptr=Decimal("1.005")))
    with pytest.raises(InvalidInput, match="from 0 to"):
        set_latest_prices(product, prices(mrp=Decimal(-1)))
    with pytest.raises(TypeError, match="Decimal"):
        set_latest_prices(product, prices(mrp=10.5))
    assert product.mrp == 0


def test_every_change_is_logged(migrated_session, user, product, details, logged):
    update_product(migrated_session, user, product.id, details)
    delete_product(migrated_session, user, product.id)
    about = "product: 0120005 TEST SUTURE"
    assert [entry[1:] for entry in logged() if entry[1] == "products"] == [
        ("products", "Create product", about),
        ("products", "Update product", about),
        ("products", "Delete product", about),
    ]
