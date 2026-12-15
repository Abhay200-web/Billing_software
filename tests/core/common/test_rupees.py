from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.common.rupees import rupees_in_words


@pytest.mark.parametrize(
    ("amount", "words"),
    [
        ("0", "Rupees Zero Only"),
        ("1", "Rupees One Only"),
        ("19", "Rupees Nineteen Only"),
        ("20", "Rupees Twenty Only"),
        ("99", "Rupees Ninety Nine Only"),
        ("100", "Rupees One Hundred Only"),
        ("101", "Rupees One Hundred One Only"),
        ("1000", "Rupees One Thousand Only"),
        ("1250", "Rupees One Thousand Two Hundred Fifty Only"),
        ("12345", "Rupees Twelve Thousand Three Hundred Forty Five Only"),
        ("100000", "Rupees One Lakh Only"),
        ("123456", "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six Only"),
        ("10000000", "Rupees One Crore Only"),
        (
            "123456789",
            (
                "Rupees Twelve Crore Thirty Four Lakh Fifty Six Thousand "
                "Seven Hundred Eighty Nine Only"
            ),
        ),
        ("1000000000", "Rupees One Hundred Crore Only"),
        ("0.50", "Fifty Paise Only"),
        ("0.01", "One Paise Only"),
        ("1250.50", "Rupees One Thousand Two Hundred Fifty and Fifty Paise Only"),
        ("100.05", "Rupees One Hundred and Five Paise Only"),
        ("0.00", "Rupees Zero Only"),
    ],
)
def test_amount_in_words(amount: str, words: str) -> None:
    assert rupees_in_words(Decimal(amount)) == words


def test_extra_decimals_round_half_up_to_paise() -> None:
    assert rupees_in_words(Decimal("1.005")) == "Rupees One and One Paise Only"
    assert rupees_in_words(Decimal("0.004")) == "Rupees Zero Only"


def test_rounding_up_carries_into_rupees() -> None:
    assert rupees_in_words(Decimal("99.999")) == "Rupees One Hundred Only"


def test_rejects_float_int_and_negative() -> None:
    for bad in (1.5, 10, "10"):
        with pytest.raises(InvalidInput):
            rupees_in_words(bad)  # type: ignore[arg-type]
    with pytest.raises(InvalidInput):
        rupees_in_words(Decimal(-1))
