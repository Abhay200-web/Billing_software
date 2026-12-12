"""WP05-B4: product transfer (FR-STK-04)."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Company
from pharmacy.db.models.stock import ProductTransfer
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import (
    ProductPrices,
    create_product,
    product_for_code,
)
from pharmacy.services.stock.batches import batches_for_product, create_batch
from pharmacy.services.stock.transfer import (
    transfer_company_products,
    transfer_product,
)

TODAY = dt.date(2026, 12, 12)


@pytest.fixture
def other(migrated_session, user) -> Company:
    return create_company(
        migrated_session, user, "34", CompanyDetails("Other Pharma", "OTHER")
    )


def test_product_takes_a_new_code_and_keeps_its_batches(
    migrated_session, user, product, other, logged
):
    prices = ProductPrices(*[Decimal("10.00")] * 4)
    batch = create_batch(migrated_session, product, "A", TODAY, prices, TODAY)
    old_code = product.code

    transfer = transfer_product(migrated_session, user, product.id, other.id)

    assert (transfer.old_code, transfer.new_code) == (old_code, "0340001")
    assert product_for_code(migrated_session, "0340001") is product
    assert product.company is other
    assert batches_for_product(migrated_session, product.id) == [batch]
    assert logged()[-1][1:3] == ("product transfer", "Transfer product")
    with pytest.raises(InvalidInput, match="already in"):
        transfer_product(migrated_session, user, product.id, other.id)


def test_all_products_of_a_company_can_be_moved_together(
    migrated_session, user, company, details, product, other
):
    create_product(migrated_session, user, company.id, "9", details)

    moved = transfer_company_products(migrated_session, user, company.id, other.id)

    assert [t.new_code for t in moved] == ["0340001", "0340002"]
    assert len(migrated_session.scalars(select(ProductTransfer)).all()) == 2
