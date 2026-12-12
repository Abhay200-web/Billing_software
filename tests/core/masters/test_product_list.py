"""WP03-B4: print-list ordering, company columns and exact rupee prices."""

from dataclasses import replace
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pharmacy.db.models.security import ActivityLog
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.product_list import product_list
from pharmacy.services.masters.products import (
    ProductPrices,
    create_product,
    set_latest_prices,
)


def test_empty_product_list(migrated_session):
    assert product_list(migrated_session) == []


def test_product_list_sorted_with_company_and_exact_prices(
    migrated_session, migrated_engine, user, company, details
):
    other = create_company(
        migrated_session, user, "13", CompanyDetails("Other Pharma", "OTHER")
    )
    for owner, number, name in (
        (company, "3", "Zinc"),
        (other, "1", "Aspirin"),
        (company, "2", "Aspirin"),
    ):
        item = create_product(
            migrated_session,
            user,
            owner.id,
            number,
            replace(details, name=name, packing="10 tablets"),
        )
        set_latest_prices(
            item,
            ProductPrices(
                Decimal("1235.14"),
                Decimal("10.01"),
                Decimal("12.50"),
                Decimal("11.05"),
            ),
        )
        migrated_session.commit()

    with Session(migrated_engine) as reader:
        before = reader.scalar(select(func.count()).select_from(ActivityLog))
        rows = product_list(reader)
        assert [(row.code, row.name) for row in rows] == [
            ("0120002", "ASPIRIN"),
            ("0130001", "ASPIRIN"),
            ("0120003", "ZINC"),
        ]
        assert [(row.company_code, row.company_name) for row in rows] == [
            ("012", "SAMPLE PHARMA"),
            ("013", "OTHER PHARMA"),
            ("012", "SAMPLE PHARMA"),
        ]
        for row in rows:
            assert row.packing == "10 TABLETS"
            assert (row.mrp, row.purchase_rate, row.sales_rate, row.ptr) == (
                Decimal("1235.14"),
                Decimal("10.01"),
                Decimal("12.50"),
                Decimal("11.05"),
            )
            assert all(
                isinstance(value, Decimal)
                for value in (row.mrp, row.purchase_rate, row.sales_rate, row.ptr)
            )
        assert reader.scalar(select(func.count()).select_from(ActivityLog)) == before
    # Returned print data remains usable after the database session is closed.
    assert rows[0].company_name == "SAMPLE PHARMA"


def test_product_list_uses_latest_company_and_prices(
    migrated_session, user, company, product
):
    from pharmacy.services.masters.companies import update_company

    update_company(
        migrated_session, user, company.id, CompanyDetails("Renamed Pharma", "NEW")
    )
    set_latest_prices(product, ProductPrices(*[Decimal("99.99")] * 4))
    migrated_session.commit()
    row = product_list(migrated_session)[0]
    assert row.company_name == "RENAMED PHARMA"
    assert row.sales_rate == Decimal("99.99")
