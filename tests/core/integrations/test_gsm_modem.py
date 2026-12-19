"""The GSM modem sender, with a fake serial port (WP15-B1). No real modem."""

import pytest
import serial

from pharmacy.common.errors import InvalidInput, SendFailed
from pharmacy.services.integrations import sms
from pharmacy.services.integrations.gsm_modem import GsmModemSender, modem_sender
from pharmacy.services.settings import update_settings


class FakePort:
    """Answers each command from a script, like a modem would."""

    def __init__(self, replies: dict[bytes, bytes]) -> None:
        self.replies = replies
        self.written: list[bytes] = []
        self.waiting = b""
        self.closed = False

    def write(self, data: bytes) -> int:
        self.written.append(data)
        key = data.rstrip(b"\r").split(b"=")[0] if data != b"\x1a" else b"\x1a"
        key = data.rstrip(b"\r") if data.rstrip(b"\r") in self.replies else key
        if data.endswith(b"\x1a"):
            key = b"\x1a"
        elif data.startswith(b"AT+CMGS"):
            key = b"AT+CMGS"
        self.waiting += self.replies.get(key, b"")
        return len(data)

    def read(self, size: int = 1) -> bytes:
        chunk, self.waiting = self.waiting[:size], self.waiting[size:]
        return chunk

    def close(self) -> None:
        self.closed = True


GOOD = {
    b"AT": b"\r\nOK\r\n",
    b"AT+CMGF=1": b"\r\nOK\r\n",
    b"AT+CMGS": b"\r\n> ",
    b"\x1a": b"\r\n+CMGS: 7\r\n\r\nOK\r\n",
}


def sender_with(port: FakePort) -> GsmModemSender:
    return GsmModemSender(lambda: port, short_wait=0.3, send_wait=0.3)


def test_a_text_goes_out_with_the_usual_modem_commands():
    port = FakePort(GOOD)
    sender_with(port).send("9876543210", "Received Rs 2000. Thank you.")
    assert port.written == [
        b"AT\r",
        b"AT+CMGF=1\r",
        b'AT+CMGS="+919876543210"\r',
        b"Received Rs 2000. Thank you.\x1a",
    ]
    assert port.closed


@pytest.mark.parametrize(
    ("bad_reply", "message"),
    [
        (b"\r\n+CME ERROR: 10\r\n", "SIM"),
        (b"\r\n+CME ERROR: 11\r\n", "PIN"),
        (b"\r\n+CMS ERROR: 331\r\n", "refused"),
    ],
)
def test_a_modem_error_becomes_a_plain_message(bad_reply, message):
    port = FakePort({**GOOD, b"\x1a": bad_reply})
    with pytest.raises(SendFailed, match=message):
        sender_with(port).send("9876543210", "Hello")
    assert port.closed


def test_a_silent_modem_times_out_and_the_port_is_closed():
    port = FakePort({})
    with pytest.raises(SendFailed, match="did not answer"):
        sender_with(port).send("9876543210", "Hello")
    assert port.closed


def test_a_port_that_cannot_open_is_a_plain_failure():
    def broken():
        raise serial.SerialException("could not open port 'COM9': secret detail")

    with pytest.raises(SendFailed, match="Check the cable") as caught:
        GsmModemSender(broken).send("9876543210", "Hello")
    assert "secret" not in caught.value.message


def test_a_long_text_is_refused_and_other_characters_become_question_marks():
    port = FakePort(GOOD)
    with pytest.raises(SendFailed, match="160"):
        sender_with(port).send("9876543210", "x" * 161)
    assert port.written == []
    sender_with(port).send("9876543210", "Rs 5 \u20b9")
    assert port.written[-1] == b"Rs 5 ?\x1a"


def test_the_waiting_list_sends_through_the_modem(migrated_session, user):
    sms.queue_sms(migrated_session, user, "9876543210", "Thank you")
    port = FakePort(GOOD)
    assert sms.send_waiting(migrated_session, user, sender_with(port)) == 1


def test_the_port_comes_from_settings(migrated_session, user):
    with pytest.raises(InvalidInput, match="COM port"):
        modem_sender(migrated_session)
    update_settings(migrated_session, user, {"sms_port": "COM3", "sms_baud": 115200})
    assert isinstance(modem_sender(migrated_session), GsmModemSender)
