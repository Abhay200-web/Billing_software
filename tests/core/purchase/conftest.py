"""Purchase fixtures use the real schema and master services."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase.entry import PurchaseItem, PurchaseRequest


@pytest.fixture
def supplier(migrated_session, user):
    return create_supplier(
        migrated_session,
        user,
        "1",
        SupplierDetails("Sample supplier", gstin="32" + "0" * 13),
    )


@pytest.fixture
def purchase_item(product):
    return PurchaseItem(
        product.id,
        " lot-a ",
        dt.date(2028, 12, 31),
        ProductPrices(Decimal(50), Decimal("33.35"), Decimal(40), Decimal(45)),
        7,
        free_quantity=1,
        discount_value=Decimal(5),
    )


@pytest.fixture
def purchase_request(supplier, purchase_item):
    return PurchaseRequest(
        dt.date(2026, 12, 13),
        supplier.id,
        " inv-1 ",
        dt.date(2026, 12, 12),
        [purchase_item],
        Decimal("233.00"),
    )
