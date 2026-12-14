"""WP02-B3: rupee conversion, half-up boundaries, and exact percentages."""

from decimal import ROUND_DOWN, Decimal, localcontext

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import (
    percentage,
    round_rupees,
    round_to_whole_rupee,
    to_rupees,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1235.14", "1235.14"),
        ("12.50", "12.50"),
        (1250, "1250.00"),
        (0, "0.00"),
        (" 12.5 ", "12.50"),
        (Decimal("0.10") + Decimal("0.20"), "0.30"),
        (Decimal("-25.10"), "-25.10"),
    ],
)
def test_conversion_keeps_rupee_units_and_two_decimals(value, expected):
    result = to_rupees(value)
    assert isinstance(result, Decimal)
    assert str(result) == expected


@pytest.mark.parametrize("convert", [to_rupees, round_rupees])
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0.0049", "0.00"),
        ("0.005", "0.01"),
        ("0.0051", "0.01"),
        ("12.504", "12.50"),
        ("12.505", "12.51"),
        ("12.506", "12.51"),
        ("12.515", "12.52"),
        ("99.995", "100.00"),
        ("-12.505", "-12.51"),
        ("-0.004", "0.00"),
    ],
)
def test_half_up_boundaries(convert, value, expected):
    assert str(convert(value)) == expected


@pytest.mark.parametrize("convert", [to_rupees, round_rupees])
@pytest.mark.parametrize(
    "value",
    [1.25, True, None, "", "abc", "1,235.14", "NaN", "Infinity", Decimal("sNaN")],
)
def test_invalid_amounts_are_rejected(convert, value):
    with pytest.raises(InvalidInput):
        convert(value)


@pytest.mark.parametrize(
    ("amount", "rate", "expected"),
    [
        ("200", "5", "10.00"),
        ("1235.14", "2.5", "30.88"),
        ("0.10", "5", "0.01"),
        ("-0.10", "5", "-0.01"),
        ("200", "0", "0.00"),
        ("200", "100", "200.00"),
        ("0", "18", "0.00"),
        (Decimal("1.005"), Decimal(50), "0.50"),
        ("1", "0.4999", "0.00"),
    ],
)
def test_percentage_rounds_only_the_final_result(amount, rate, expected):
    assert str(percentage(amount, rate)) == expected


@pytest.mark.parametrize(
    ("amount", "rate"),
    [(1.25, "5"), ("100", 2.5), (True, "5"), ("100", "NaN")],
)
def test_percentage_rejects_inexact_or_invalid_inputs(amount, rate):
    with pytest.raises(InvalidInput):
        percentage(amount, rate)


def test_helpers_do_not_depend_on_or_change_callers_decimal_context():
    with localcontext() as context:
        context.prec = 4
        context.rounding = ROUND_DOWN
        assert round_rupees("9999999999.995") == Decimal("10000000000.00")
        assert percentage("1235.14", "2.5") == Decimal("30.88")
        assert context.prec == 4
        assert context.rounding == ROUND_DOWN


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("10.49", "10.00"),
        ("10.50", "11.00"),
        ("0.50", "1.00"),
        ("0.49", "0.00"),
        (7, "7.00"),
    ],
)
def test_whole_rupee_rounding_sends_50_paise_up(value, expected):
    assert str(round_to_whole_rupee(value)) == expected


def test_whole_rupee_rounding_refuses_a_float():
    with pytest.raises(InvalidInput):
        round_to_whole_rupee(10.5)
