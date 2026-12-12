"""Email from the shop's own account (WP15-B2, FR-INT-02, decision Q16).

The server, port and address come from Settings. The password (for Gmail, an
"app password") is kept in the Windows Credential Manager, never in the
database, so it is not in any backup. It is saved per PC.
"""

import logging
import mimetypes
import smtplib
import ssl
from collections.abc import Sequence
from email.message import EmailMessage
from pathlib import Path

import keyring
from keyring.errors import KeyringError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, SendFailed
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services import settings
from pharmacy.services.security import activity

SCREEN_EMAIL = "email"
KEYRING_SERVICE = "Billing Software email"
SSL_PORT = 465  # encrypted from the start; other ports switch with STARTTLS
TIMEOUT_SECONDS = 30
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}  # a test server, no encryption

logger = logging.getLogger(__name__)


def save_password(session: Session, user: User, password: str) -> None:
    """Remember the password of the email address in Settings, on this PC."""
    address = _sender(session)
    # Gmail shows an app password in groups with spaces.
    password = "".join(password.split())
    if not password:
        raise InvalidInput("Enter the email password.")
    try:
        keyring.set_password(KEYRING_SERVICE, address, password)
    except KeyringError as error:
        logger.exception("Could not save the email password")
        raise SendFailed("Windows could not save the email password.") from error
    with unit_of_work(session):
        activity.log(session, user, SCREEN_EMAIL, "Save email password", address)


def send_email(
    session: Session,
    user: User,
    to: str,
    subject: str,
    body: str,
    attachments: Sequence[Path] = (),
) -> None:
    """Send one email, for example a bill or a report as PDF.

    It needs the internet and can take some seconds, so a screen should not
    call it inside another unit_of_work.
    """
    sender = _sender(session)
    message = _message(sender, to, subject, body, attachments)
    _deliver(session, sender, message)
    with unit_of_work(session):
        details = f"to: {message['To']}, subject: {message['Subject']}"
        activity.log(session, user, SCREEN_EMAIL, "Send email", details)


def _sender(session: Session) -> str:
    address = settings.get_text(session, "smtp_user")
    if not address:
        raise InvalidInput("Enter the shop's email address in Settings.")
    return address


def _message(
    sender: str, to: str, subject: str, body: str, attachments: Sequence[Path]
) -> EmailMessage:
    to = to.strip()
    name, _, domain = to.partition("@")
    if not name or not domain or any(c in to for c in " ,;<>\r\n"):
        raise InvalidInput("Enter one email address to send to.")
    subject = subject.strip()
    if not subject or "\n" in subject or "\r" in subject:
        raise InvalidInput("Enter a subject on one line.")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    for path in attachments:
        try:
            content = path.read_bytes()
        except OSError as error:
            raise InvalidInput(f"The file {path.name} cannot be read.") from error
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        maintype, subtype = kind.split("/", 1)
        message.add_attachment(
            content, maintype=maintype, subtype=subtype, filename=path.name
        )
    return message


def _deliver(session: Session, sender: str, message: EmailMessage) -> None:
    host = settings.get_text(session, "smtp_host")
    port = settings.get_int(session, "smtp_port")
    local = host in _LOCAL_HOSTS
    try:
        password = keyring.get_password(KEYRING_SERVICE, sender)
        if password is None and not local:
            raise InvalidInput("Enter the email password in Settings.")
        if port == SSL_PORT:
            client = smtplib.SMTP_SSL(
                host,
                port,
                timeout=TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        with client:
            if port != SSL_PORT and not local:
                # Fails rather than sending the password unencrypted.
                client.starttls(context=ssl.create_default_context())
            if password is not None:
                client.login(sender, password)
            client.send_message(message)
    except smtplib.SMTPAuthenticationError as error:
        raise SendFailed(
            "The email password was not accepted. For Gmail, use an app password."
        ) from error
    except smtplib.SMTPRecipientsRefused as error:
        raise SendFailed(f"The server refused the address {message['To']}.") from error
    except (OSError, KeyringError) as error:  # includes every SMTP error
        logger.exception("Email was not sent")
        raise SendFailed(
            "The email was not sent. Check the internet connection and the "
            "email settings."
        ) from error
