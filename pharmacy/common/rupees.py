"""Amount in words, in Indian numbering (WP16-B2, FR-BIL-17, FR-PDF-02).

Example: Decimal("1250.50") -> "Rupees One Thousand Two Hundred Fifty
and Fifty Paise Only".
"""

from decimal import Decimal

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import round_rupees

_UNITS = [
    "Zero",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
    "Seventeen",
    "Eighteen",
    "Nineteen",
]
_TENS = [
    "_",
    "_",
    "Twenty",
    "Thirty",
    "Forty",
    "Fifty",
    "Sixty",
    "Seventy",
    "Eighty",
    "Ninety",
]
# (divisor, name), largest first. Indian grouping: 3 digits, then pairs.
_PLACES = (
    (10_000_000, "Crore"),
    (100_000, "Lakh"),
    (1_000, "Thousand"),
    (100, "Hundred"),
)


def _below_hundred(number: int) -> str:
    if number < 20:
        return _UNITS[number]
    tens, units = divmod(number, 10)
    return _TENS[tens] + (f" {_UNITS[units]}" if units else "")


def _words(number: int) -> str:
    """Words for a positive whole number."""
    if number < 100:
        return _below_hundred(number)
    for divisor, name in _PLACES:
        if number >= divisor:
            count, rest = divmod(number, divisor)
            text = f"{_words(count)} {name}"
            return f"{text} {_words(rest)}" if rest else text
    raise AssertionError("unreachable")  # pragma: no cover


def rupees_in_words(amount: Decimal) -> str:
    """Write an amount in rupees as words, with the paise part if any.

    ASSUMPTION: the wording "Rupees ... and ... Paise Only" follows the
    usual Indian bill style; the legacy RUPEES.bas was not available to
    compare. Change it here only, so every print agrees.
    """
    if not isinstance(amount, Decimal):
        raise InvalidInput("Give the amount as a Decimal.")
    value = round_rupees(amount)
    if value < 0:
        raise InvalidInput("An amount in words cannot be negative.")
    rupees, paise = divmod(int(value * 100), 100)
    if rupees == 0 and paise == 0:
        return "Rupees Zero Only"
    parts = []
    if rupees:
        parts.append(f"Rupees {_words(rupees)}")
    if paise:
        parts.append(f"{_words(paise)} Paise")
    return " and ".join(parts) + " Only"
