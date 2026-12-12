"""WP15-B2: email (FR-INT-02). Uses a mail server inside the test."""

import base64
import socketserver
import threading
from email import message_from_bytes, policy

import pytest

from pharmacy.common.errors import InvalidInput, SendFailed
from pharmacy.services import settings
from pharmacy.services.integrations import email


class MailHandler(socketserver.StreamRequestHandler):
    def reply(self, text: str) -> None:
        self.wfile.write(f"{text}\r\n".encode())

    def handle(self) -> None:
        self.reply("220 test")
        while line := self.rfile.readline():
            command = line.decode().strip()
            verb = command.split(" ")[0].upper()
            if verb == "EHLO":
                self.reply("250-test\r\n250 AUTH PLAIN")
            elif verb == "AUTH":
                self.server.logins.append(base64.b64decode(command.split()[-1]))
                self.reply("235 ok")
            elif verb == "DATA":
                self.reply("354 send it")
                data = b"".join(iter(self.rfile.readline, b".\r\n"))
                self.server.messages.append(data)
                self.reply("250 ok")
            elif verb == "QUIT":
                self.reply("221 bye")
                return
            else:
                self.reply("250 ok")


@pytest.fixture
def server():
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), MailHandler) as mail:
        mail.messages, mail.logins = [], []
        threading.Thread(target=mail.serve_forever, daemon=True).start()
        yield mail
        mail.shutdown()


@pytest.fixture
def vault(monkeypatch) -> dict:
    """Stands in for the Windows Credential Manager."""
    saved: dict = {}
    monkeypatch.setattr(
        email.keyring,
        "set_password",
        lambda service, name, password: saved.__setitem__((service, name), password),
    )
    monkeypatch.setattr(
        email.keyring,
        "get_password",
        lambda service, name: saved.get((service, name)),
    )
    return saved


@pytest.fixture
def configured(migrated_session, user, server):
    settings.update_settings(
        migrated_session,
        user,
        {
            "smtp_host": "127.0.0.1",
            "smtp_port": server.server_address[1],
            "smtp_user": "shop@example.com",
        },
    )


def test_email_with_a_pdf_is_sent_and_logged(
    migrated_session, user, server, vault, configured, logged, tmp_path
):
    pdf = tmp_path / "bill 1.pdf"
    pdf.write_bytes(b"%PDF-test")
    email.save_password(migrated_session, user, "abcd efgh")

    email.send_email(
        migrated_session, user, "c@example.com", "Your bill", "Attached.", [pdf]
    )

    sent = message_from_bytes(server.messages[0], policy=policy.default)
    assert (sent["From"], sent["To"]) == ("shop@example.com", "c@example.com")
    [attached] = sent.iter_attachments()
    assert (attached.get_filename(), attached.get_content()) == (
        "bill 1.pdf",
        b"%PDF-test",
    )
    assert server.logins == [b"\0shop@example.com\0abcdefgh"]
    assert logged()[-1][1:] == (
        "email",
        "Send email",
        "to: c@example.com, subject: Your bill",
    )
    assert all("abcdefgh" not in row[3] for row in logged())


def test_password_is_required_for_a_real_server(migrated_session, user, vault):
    settings.update_settings(migrated_session, user, {"smtp_user": "shop@example.com"})
    with pytest.raises(InvalidInput, match="email password"):
        email.send_email(migrated_session, user, "c@example.com", "Hi", "")


def test_no_server_gives_a_plain_message_and_no_log(
    migrated_session, user, server, vault, configured, logged
):
    server.shutdown()
    server.server_close()
    with pytest.raises(SendFailed, match="was not sent"):
        email.send_email(migrated_session, user, "c@example.com", "Hi", "")
    assert logged()[-1][2] != "Send email"


@pytest.mark.parametrize("to", ["", "nobody", "a@x.com, b@x.com"])
def test_wrong_address_is_refused(migrated_session, user, vault, configured, to):
    with pytest.raises(InvalidInput, match="one email address"):
        email.send_email(migrated_session, user, to, "Hi", "")
