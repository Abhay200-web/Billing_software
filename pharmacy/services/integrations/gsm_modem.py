"""Send texts through a GSM modem on a serial (COM) port (WP15-B1, FR-INT-01).

This is the `SmsSender` for the waiting list in `sms.py`. It uses the standard
text-mode commands every GSM modem understands: `AT`, `AT+CMGF=1` and
`AT+CMGS`. The port and speed come from the `sms_port` and `sms_baud` settings.
The shop's modem model is not known yet (decision D9), so this has only been
tested with a fake port: check it with the real modem before relying on it.

Each message opens the port, sends and closes it, so nothing stays locked.
Run it away from the screen thread: sending can take some seconds.
"""

import time
from collections.abc import Callable
from typing import Protocol

import serial

from pharmacy.common.errors import InvalidInput, SendFailed
from pharmacy.services.settings import get_int, get_text

MAX_TEXT = 160  # one plain text message; longer ones need a different sender
_CTRL_Z = b"\x1a"
_SHORT_WAIT, _SEND_WAIT = 5.0, 40.0


class SerialLink(Protocol):
    def write(self, data: bytes, /) -> int | None: ...

    def read(self, size: int = 1, /) -> bytes:
        """Up to `size` bytes, or nothing when none has arrived yet."""

    def close(self) -> None: ...


class GsmModemSender:
    """Satisfies `SmsSender`. `open_port` returns a ready serial port."""

    def __init__(
        self,
        open_port: Callable[[], SerialLink],
        *,
        short_wait: float = _SHORT_WAIT,
        send_wait: float = _SEND_WAIT,
    ) -> None:
        self._open_port = open_port
        self._short_wait = short_wait
        self._send_wait = send_wait

    def send(self, phone: str, text: str) -> None:
        if len(text) > MAX_TEXT:
            raise SendFailed(f"The message is longer than {MAX_TEXT} characters.")
        body = text.encode("ascii", errors="replace")
        try:
            link = self._open_port()
        except (serial.SerialException, OSError, ValueError):
            raise SendFailed(
                "Could not open the modem. Check the cable and the port in Settings."
            ) from None
        try:
            self._talk(link, phone, body)
        except (serial.SerialException, OSError):
            raise SendFailed("The modem stopped answering. Check the cable.") from None
        finally:
            link.close()

    def _talk(self, link: SerialLink, phone: str, body: bytes) -> None:
        self._command(link, b"AT", b"OK", self._short_wait)
        self._command(link, b"AT+CMGF=1", b"OK", self._short_wait)  # text mode
        number = f"+91{phone}".encode("ascii")
        self._command(link, b'AT+CMGS="' + number + b'"', b">", self._short_wait)
        link.write(body + _CTRL_Z)
        # The modem answers "+CMGS: <n>" and OK once the network accepts it.
        self._wait_for(link, b"OK", self._send_wait)

    def _command(self, link: SerialLink, command: bytes, ending: bytes, wait: float):
        link.write(command + b"\r")
        self._wait_for(link, ending, wait)

    @staticmethod
    def _wait_for(link: SerialLink, ending: bytes, wait: float) -> None:
        reply = b""
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            chunk = link.read(64)
            if not chunk:
                time.sleep(0.02)
                continue
            reply += chunk
            if b"ERROR" in reply:
                raise SendFailed(_error_text(reply))
            if ending in reply:
                return
        raise SendFailed(
            "The modem did not answer in time. Check the modem and signal."
        )


def _error_text(reply: bytes) -> str:
    text = reply.decode("ascii", errors="replace")
    if "SIM" in text or "CME ERROR: 10" in text:
        return "The modem has no SIM card or it is not ready."
    if "CME ERROR: 11" in text or "CME ERROR: 12" in text:
        return "The SIM card needs its PIN. Remove the PIN lock."
    return "The modem refused the message. Check the SIM balance and signal."


def modem_sender(session) -> GsmModemSender:
    """The sender for the port and speed chosen in Settings."""
    port = get_text(session, "sms_port")
    if not port:
        raise InvalidInput("Choose the modem's COM port in Settings first.")
    baud = get_int(session, "sms_baud")
    return GsmModemSender(lambda: serial.Serial(port, baud, timeout=0.2))
