"""The SMS waiting list, with a fake sender (WP15-B1)."""

import pytest

from pharmacy.common.errors import InvalidInput, NotFound, SendFailed
from pharmacy.services.integrations import sms


class FakeSender:
    """Fails the first `failures` sends, then accepts everything."""

    def __init__(self, failures: int = 0) -> None:
        self.failures = failures
        self.sent: list[tuple[str, str]] = []

    def send(self, phone: str, text: str) -> None:
        if self.failures:
            self.failures -= 1
            raise SendFailed("No signal.")
        self.sent.append((phone, text))


def only_message(session):
    session.rollback()  # see only what was really saved
    [message] = sms.list_messages(session)
    return message


def test_queued_message_is_sent_once(migrated_session, user, logged):
    sms.queue_sms(migrated_session, user, "+91 98765-43210", " Received Rs 2000 ")
    sender = FakeSender()
    assert sms.send_waiting(migrated_session, user, sender) == 1
    assert sms.send_waiting(migrated_session, user, sender) == 0
    assert sender.sent == [("9876543210", "Received Rs 2000")]
    message = only_message(migrated_session)
    assert (message.status, message.tries) == ("sent", 1)
    assert message.sent_at is not None
    assert [entry[2] for entry in logged()] == ["Queue SMS", "Send SMS"]


def test_message_waits_and_goes_out_on_a_later_try(migrated_session, user):
    sms.queue_sms(migrated_session, user, "9876543210", "Hello")
    sender = FakeSender(failures=1)
    assert sms.send_waiting(migrated_session, user, sender) == 0
    message = only_message(migrated_session)
    assert (message.status, message.tries, message.last_error) == (
        "waiting",
        1,
        "No signal.",
    )
    assert sms.send_waiting(migrated_session, user, sender) == 1
    assert only_message(migrated_session).last_error == ""


def test_three_failures_then_sent_again_by_hand(migrated_session, user):
    queued = sms.queue_sms(migrated_session, user, "9876543210", "Hello")
    sender = FakeSender(failures=3)
    for _ in range(4):  # the fourth run must not try a failed message
        sms.send_waiting(migrated_session, user, sender)
    message = only_message(migrated_session)
    assert (message.status, message.tries, sender.sent) == ("failed", 3, [])

    sms.retry_sms(migrated_session, user, queued.id)
    assert sms.send_waiting(migrated_session, user, sender) == 1


def test_one_failure_does_not_stop_the_others(migrated_session, user):
    sms.queue_sms(migrated_session, user, "9876543210", "First")
    sms.queue_sms(migrated_session, user, "9876543211", "Second")
    sender = FakeSender(failures=1)
    assert sms.send_waiting(migrated_session, user, sender) == 1
    assert sender.sent == [("9876543211", "Second")]


@pytest.mark.parametrize(
    ("phone", "text"),
    [("12345", "Hello"), ("98765abcde", "Hello"), ("9876543210", "  ")],
)
def test_bad_message_is_not_queued(migrated_session, user, phone, text):
    with pytest.raises(InvalidInput):
        sms.queue_sms(migrated_session, user, phone, text)
    assert sms.list_messages(migrated_session) == []


def test_only_a_failed_message_can_be_retried(migrated_session, user):
    queued = sms.queue_sms(migrated_session, user, "9876543210", "Hello")
    with pytest.raises(InvalidInput, match="Only a failed"):
        sms.retry_sms(migrated_session, user, queued.id)
    with pytest.raises(NotFound):
        sms.retry_sms(migrated_session, user, queued.id + 1)
