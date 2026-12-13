"""WP09-B4: old unpaid bills and releases."""

import datetime as dt

import pytest
from sqlalchemy.orm import Session

from pharmacy.common.errors import ConfirmationNeeded, NotAllowed
from pharmacy.db.models.masters import Customer
from pharmacy.db.models.security import User
from pharmacy.services.masters.customers import CustomerDetails, create_customer
from pharmacy.services.receipts.release import (
    release_customer,
    release_list,
    withdraw_release,
)
from tests.core.billing.conftest import TODAY

LONG_AGO = TODAY - dt.timedelta(days=45)


@pytest.fixture
def manager(migrated_session):
    row = User(username="manager", password_hash="x", is_administrator=True)
    migrated_session.add(row)
    migrated_session.commit()
    return row


@pytest.fixture
def clinic(migrated_session, user, add, save):
    """A customer with 30 days to pay and a bill 45 days old."""
    customer = create_customer(
        migrated_session, user, "2", CustomerDetails("Clinic", credit_days=30)
    )
    add("B1", 20)
    save(is_cash=False, customer_id=customer.id, bill_date=LONG_AGO)
    return customer


def test_an_old_unpaid_bill_warns_and_can_be_passed(clinic, save):
    with pytest.raises(ConfirmationNeeded, match="unpaid for 45 days"):
        save(customer_id=clinic.id)  # a cash bill is warned too

    assert save(customer_id=clinic.id, confirmed=True).number == 2


def test_a_release_skips_the_warning_once(
    migrated_engine, migrated_session, manager, clinic, save
):
    release_customer(migrated_session, manager, clinic.id, today=TODAY)

    save(customer_id=clinic.id)

    with Session(migrated_engine) as reader:
        assert not reader.get(Customer, clinic.id).released
    with pytest.raises(ConfirmationNeeded):
        save(customer_id=clinic.id)
    rows = release_list(migrated_session, TODAY, TODAY)
    assert [(row.customer.name, row.released_on) for row in rows] == [("CLINIC", TODAY)]


def test_only_an_administrator_releases(migrated_session, user, manager, clinic, save):
    with pytest.raises(NotAllowed):
        release_customer(migrated_session, user, clinic.id)

    release_customer(migrated_session, manager, clinic.id, today=TODAY)
    withdraw_release(migrated_session, manager, clinic.id)
    with pytest.raises(ConfirmationNeeded):
        save(customer_id=clinic.id)
