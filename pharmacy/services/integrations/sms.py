"""Text messages through a waiting list (WP15-B1, FR-INT-01).

A message is saved first and sent afterwards, so it is not lost when the
modem or the internet is down. The shop has not chosen how to send yet
(decision D9): a GSM modem or an online service is added later as an SmsSender.
"""

import logging
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotFound, SendFailed
from pharmacy.db.base import local_now
from pharmacy.db.models.messages import SmsMessage
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.security import activity

SCREEN_SMS = "sms"
MAX_TRIES = 3
WAITING, SENT, FAILED = "waiting", "sent", "failed"

logger = logging.getLogger(__name__)


class SmsSender(Protocol):
    def send(self, phone: str, text: str) -> None:
        """Send to a ten digit mobile number, or raise SendFailed."""


def queue_sms(session: Session, user: User, phone: str, text: str) -> SmsMessage:
    """Put one message on the waiting list. It is not sent yet."""
    number = _mobile_number(phone)
    text = text.strip()
    if not text:
        raise InvalidInput("Enter the message.")
    with unit_of_work(session):
        message = _add(session, user, number, text)
    return message


def add_message_if_mobile(session: Session, user: User, phone: str, text: str) -> None:
    """Queue a document's message inside the document's own unit of work.

    A missing or unusable number queues nothing: it must not stop the document.
    """
    try:
        number = _mobile_number(phone)
    except InvalidInput:
        return
    _add(session, user, number, text)


def drop_waiting(session: Session, user: User, text_start: str) -> None:
    """Inside a unit of work, remove unsent messages that start with this."""
    query = select(SmsMessage).where(
        SmsMessage.status == WAITING,
        SmsMessage.text.startswith(text_start, autoescape=True),
    )
    for message in session.scalars(query):
        session.delete(message)
        activity.log(session, user, SCREEN_SMS, "Remove SMS", message.phone)


def _add(session: Session, user: User, number: str, text: str) -> SmsMessage:
    message = SmsMessage(phone=number, text=text)
    session.add(message)
    activity.log(session, user, SCREEN_SMS, "Queue SMS", number)
    return message


def send_waiting(session: Session, user: User, sender: SmsSender) -> int:
    """Try each waiting message once, oldest first. Return how many were sent.

    Each result is saved on its own, so a later problem cannot make a sent
    message go out again. After MAX_TRIES failures a message is marked failed.
    Sending can take some seconds: do not call this inside another unit_of_work.
    """
    sent = 0
    for message in list_messages(session, WAITING):
        try:
            sender.send(message.phone, message.text)
        except SendFailed as error:
            logger.warning("SMS %s was not sent: %s", message.id, error.message)
            with unit_of_work(session):
                message.tries += 1
                message.last_error = error.message[:255]
                if message.tries >= MAX_TRIES:
                    message.status = FAILED
                    activity.log(session, user, SCREEN_SMS, "SMS failed", message.phone)
        else:
            with unit_of_work(session):
                message.tries += 1
                message.status = SENT
                message.sent_at = local_now()
                message.last_error = ""
                activity.log(session, user, SCREEN_SMS, "Send SMS", message.phone)
            sent += 1
    return sent


def retry_sms(session: Session, user: User, message_id: int) -> None:
    """Put a failed message back on the waiting list."""
    with unit_of_work(session):
        message = session.get(SmsMessage, message_id)
        if message is None:
            raise NotFound()
        if message.status != FAILED:
            raise InvalidInput("Only a failed message can be sent again.")
        message.status = WAITING
        message.tries = 0
        message.last_error = ""
        activity.log(session, user, SCREEN_SMS, "Retry SMS", message.phone)


def list_messages(session: Session, status: str | None = None) -> list[SmsMessage]:
    """Messages oldest first, for one status or all of them."""
    query = select(SmsMessage).order_by(SmsMessage.id)
    if status is not None:
        query = query.where(SmsMessage.status == status)
    return list(session.scalars(query))


def _mobile_number(phone: str) -> str:
    number = phone.replace(" ", "").replace("-", "").removeprefix("+91")
    if len(number) != 10 or not (number.isascii() and number.isdigit()):
        raise InvalidInput("Enter a 10 digit mobile number.")
    return number
