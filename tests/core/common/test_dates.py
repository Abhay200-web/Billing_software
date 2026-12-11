"""WP05-B1: the expiry month of a batch."""

import datetime as dt

import pytest

from pharmacy.common.dates import format_expiry, parse_expiry
from pharmacy.common.errors import InvalidInput


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("01-30", dt.date(2030, 1, 31)),
        (" 4/27 ", dt.date(2027, 4, 30)),
        ("02-2028", dt.date(2028, 2, 29)),  # leap year
    ],
)
def test_expiry_is_the_last_day_of_the_month(typed, expected):
    assert parse_expiry(typed) == expected


@pytest.mark.parametrize("typed", ["", "13-30", "00-30", "0130", "01-1930", "01-30-1"])
def test_wrong_expiry_is_rejected(typed):
    with pytest.raises(InvalidInput, match="for example 01-30"):
        parse_expiry(typed)


def test_expiry_is_printed_as_month_and_year():
    assert format_expiry(dt.date(2030, 1, 31)) == "01-30"
    assert format_expiry(None) == ""
