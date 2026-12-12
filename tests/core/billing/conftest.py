"""Fixtures shared by the billing tests."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.stock import Batch
from pharmacy.services.billing.bills import BillRequest, SaleItem, save_bill
from pharmacy.services.masters.customers import CustomerDetails, create_customer
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post

TODAY = dt.date(2026, 12, 12)
FAR = dt.date(2030, 1, 31)


def money(text: str) -> Decimal:
    return Decimal(text)


@pytest.fixture
def add(migrated_session, product):
    """Add a batch with stock. Later calls are newer stock."""
    count = iter(range(1, 28))

    def add_batch(batch_no, stock, rate="100.00", expiry=FAR) -> Batch:
        prices = ProductPrices(
            money("150.00"), money("80.00"), money(rate), money("90")
        )
        day = dt.date(2026, 1, next(count))
        batch = create_batch(migrated_session, product, batch_no, expiry, prices, day)
        post(migrated_session, [Movement(batch, stock)], Reason.PURCHASE, "P1", day)
        migrated_session.commit()
        return batch

    return add_batch


@pytest.fixture
def hospital(migrated_session, user):
    details = CustomerDetails(
        "City Hospital", address_line_1="Main Road", gstin="32ABCDE1234F1Z5"
    )
    return create_customer(migrated_session, user, "1", details)


@pytest.fixture
def save(migrated_session, user, product):
    """Save a bill for the test product; cash unless told otherwise."""

    def run(quantity=1, *, confirmed=False, **changes) -> Bill:
        item = SaleItem(product.id, quantity)
        request = BillRequest(TODAY, True, [item], customer_name="Walk in")
        request = replace(request, **changes)
        return save_bill(
            migrated_session, user, request, confirmed=confirmed, today=TODAY
        )

    return run
