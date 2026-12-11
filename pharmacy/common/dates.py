"""Date helpers: the expiry month printed on a batch."""

import calendar
import datetime as dt
import re

from pharmacy.common.errors import InvalidInput

# "01-30", "1/30" or "01-2030": month, then year.
_EXPIRY = re.compile(r"([0-9]{1,2})[-/](?:20)?([0-9]{2})")


def parse_expiry(text: str) -> dt.date:
    """Turn a typed expiry month into the last day of that month.

    A batch can be used until its expiry month ends, so "01-30" is
    31 January 2030.
    """
    match = _EXPIRY.fullmatch(text.strip())
    month, year = (int(part) for part in match.groups()) if match else (0, 0)
    if not 1 <= month <= 12:
        raise InvalidInput("Enter the expiry as month and year, for example 01-30.")
    year += 2000
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def format_expiry(expiry: dt.date | None) -> str:
    """Return the expiry as printed on a bill: "01-30", or "" if there is none."""
    return "" if expiry is None else f"{expiry:%m-%y}"
