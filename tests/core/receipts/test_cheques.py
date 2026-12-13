"""WP09-B2: cheque cleared date and the cheques still waiting."""

import datetime as dt

import pytest

from pharmacy.common.errors import NotAllowed
from pharmacy.services.receipts.cheques import cheques, set_cleared_date
from pharmacy.services.receipts.receipts import ReceiptMode, cancel_receipt
from tests.core.billing.conftest import TODAY

DAY = dt.timedelta(days=1)


@pytest.fixture
def cheque(bills, receive):
    def run(amount="50.00", cheque_date=TODAY, mode=ReceiptMode.CHEQUE):
        return receive(amount, mode=mode, cheque_date=cheque_date)

    return run


def waiting(session, date_from=TODAY - 5 * DAY, date_to=TODAY + 5 * DAY, **options):
    return [receipt.id for receipt in cheques(session, date_from, date_to, **options)]


def test_clearing_a_cheque_takes_it_off_the_list(
    migrated_session, user, cheque, logged
):
    first = cheque(cheque_date=TODAY - DAY)
    second = cheque(mode=ReceiptMode.DD)

    set_cleared_date(migrated_session, user, first.id, TODAY + DAY)

    migrated_session.rollback()  # see only what was really saved
    assert waiting(migrated_session) == [second.id]
    assert waiting(migrated_session, include_cleared=True) == [first.id, second.id]
    assert first.cleared_date == TODAY + DAY
    assert logged()[-1][1:3] == ("receipts", "Cheque cleared date")


def test_a_wrong_cleared_date_can_be_removed(migrated_session, user, cheque):
    receipt = cheque()
    set_cleared_date(migrated_session, user, receipt.id, TODAY)

    set_cleared_date(migrated_session, user, receipt.id, None)

    assert waiting(migrated_session) == [receipt.id]


def test_list_leaves_out_cash_cancelled_and_other_dates(
    migrated_session, user, cheque, receive
):
    wanted = cheque(cheque_date=TODAY - DAY)
    cheque(cheque_date=TODAY + 2 * DAY)  # written for a later day
    cancel_receipt(migrated_session, user, cheque().id)
    receive("50.00")  # cash

    assert waiting(migrated_session, TODAY - DAY, TODAY + DAY) == [wanted.id]


def test_cash_and_cancelled_receipts_cannot_be_cleared(
    migrated_session, user, cheque, receive
):
    cash = receive("50.00")
    cancelled = cheque()
    cancel_receipt(migrated_session, user, cancelled.id)

    for receipt in (cash, cancelled):
        with pytest.raises(NotAllowed):
            set_cleared_date(migrated_session, user, receipt.id, TODAY)
