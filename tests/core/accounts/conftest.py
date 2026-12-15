"""The transfer reads real bills, receipts and purchases, so it reuses their fixtures."""

import pytest

from pharmacy.services.settings import update_settings
from tests.core.billing.conftest import add, hospital, save
from tests.core.purchase.conftest import purchase_item, purchase_request, supplier
from tests.core.receipts.conftest import bills, receive

__all__ = [
    "add",
    "bills",
    "hospital",
    "purchase_item",
    "purchase_request",
    "receive",
    "save",
    "supplier",
]


@pytest.fixture
def tax_accounts(migrated_session, user):
    update_settings(
        migrated_session,
        user,
        {
            "ledger_cgst_paid": "1400001",
            "ledger_sgst_paid": "1400002",
            "ledger_igst_paid": "1400003",
        },
    )
