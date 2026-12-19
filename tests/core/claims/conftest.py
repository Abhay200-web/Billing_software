"""Fixtures for the claim, company-return and damage tests."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post

DAY = dt.date(2026, 12, 16)
PRICES = ProductPrices(Decimal(150), Decimal(100), Decimal(120), Decimal(110))


@pytest.fixture
def stocked_batch(migrated_session, product):
    """A batch of 10 bought in 2025 that has already expired."""
    batch = create_batch(
        migrated_session,
        product,
        "OLD-BATCH",
        dt.date(2026, 1, 31),
        PRICES,
        dt.date(2025, 1, 1),
    )
    post(migrated_session, [Movement(batch, 10)], Reason.PURCHASE, "SAMPLE", DAY)
    migrated_session.commit()
    return batch
