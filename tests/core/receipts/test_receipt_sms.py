"""WP15-B1: the text message to the customer when a receipt is saved."""

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.integrations.sms import SENT, list_messages, send_waiting
from pharmacy.services.receipts.receipts import cancel_receipt
from pharmacy.services.settings import update_settings
from tests.core.billing.conftest import TODAY

DATE = f"{TODAY:%d-%m-%Y}"


@pytest.fixture
def sms_on(migrated_session, user, hospital):
    hospital.phone = "+91 98765-43210"
    migrated_session.commit()
    update_settings(migrated_session, user, {"sms_receipts": True})


class Sender:
    def send(self, phone: str, text: str) -> None:
        pass


def test_a_receipt_queues_the_amount_and_the_balance(
    migrated_session, sms_on, bills, receive
):
    receipt = receive(200)
    (message,) = list_messages(migrated_session)
    assert message.phone == "9876543210"
    assert message.text == (
        f"Received Rs 200.00, receipt {receipt.number} dated {DATE}. "
        "Balance Rs 430.00. Thank you."
    )


def test_nothing_is_queued_when_switched_off(
    migrated_session, hospital, bills, receive
):
    hospital.phone = "9876543210"
    migrated_session.commit()
    receive(200)
    assert list_messages(migrated_session) == []


@pytest.mark.parametrize("phone", ["", "0487 2421234", "9876543210, 9876543211"])
def test_a_missing_or_unusable_number_does_not_stop_the_receipt(
    migrated_session, sms_on, hospital, bills, receive, phone
):
    hospital.phone = phone
    migrated_session.commit()
    assert receive(200).id is not None
    assert list_messages(migrated_session) == []


def test_a_refused_receipt_queues_nothing(migrated_session, sms_on, bills, receive):
    with pytest.raises(InvalidInput):
        receive(10000)
    assert list_messages(migrated_session) == []


def test_cancel_removes_only_that_receipts_unsent_message(
    migrated_session, user, sms_on, bills, receive
):
    first = receive(100)
    second = receive(100)
    cancel_receipt(migrated_session, user, first.id)
    (left,) = list_messages(migrated_session)
    assert f"receipt {second.number} " in left.text


def test_cancel_keeps_a_message_already_sent(
    migrated_session, user, sms_on, bills, receive
):
    receipt = receive(100)
    send_waiting(migrated_session, user, Sender())
    cancel_receipt(migrated_session, user, receipt.id)
    assert [message.status for message in list_messages(migrated_session)] == [SENT]
