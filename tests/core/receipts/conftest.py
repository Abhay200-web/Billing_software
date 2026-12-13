"""Receipts pay real bills, so these tests reuse the billing fixtures."""

import datetime as dt
from dataclasses import replace

import pytest

from pharmacy.db.models.receipts import Receipt
from pharmacy.services.receipts.receipts import ReceiptRequest, save_receipt
from tests.core.billing import conftest as billing
from tests.core.billing.conftest import TODAY, money

# The billing fixtures, shared with the tests here.
add, hospital, save = billing.add, billing.hospital, billing.save


@pytest.fixture
def bills(add, save, hospital):
    """Three credit bills of Rs 105, 210 and 315, saved newest date first."""
    add("A", 100)
    credit = {"is_cash": False, "customer_id": hospital.id}
    third = save(3, **credit)
    second = save(2, bill_date=TODAY - dt.timedelta(days=1), **credit)
    first = save(1, bill_date=TODAY - dt.timedelta(days=2), **credit)
    return [first, second, third]


@pytest.fixture
def receive(migrated_session, user, hospital):
    def run(amount, **changes) -> Receipt:
        request = ReceiptRequest(TODAY, hospital.id, money(amount))
        return save_receipt(migrated_session, user, replace(request, **changes))

    return run
