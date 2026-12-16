"""WP10-B1 claim valuation: no GST, exact money and adjustment recalculation."""

from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.claims.calculator import ClaimLineInput, calculate_claim

D = Decimal


def test_five_boxes_at_hundred_rupees_claim_five_hundred_without_gst():
    result = calculate_claim([ClaimLineInput(5, D("100.00"))])
    assert result.line_totals == (D("500.00"),)
    assert result.total == D("500.00")


def test_adjusting_quantity_or_rate_recalculates_without_adding_old_value():
    original = ClaimLineInput(5, D("100.00"))
    assert calculate_claim([original]).total == D("500.00")
    assert calculate_claim([ClaimLineInput(3, original.rate)]).total == D("300.00")
    assert calculate_claim([ClaimLineInput(5, D("90.00"))]).total == D("450.00")
    assert original == ClaimLineInput(5, D("100.00"))


def test_multiple_lines_add_exact_rupees():
    result = calculate_claim(
        [ClaimLineInput(3, D("0.10")), ClaimLineInput(2, D("0.20"))]
    )
    assert result.line_totals == (D("0.30"), D("0.40"))
    assert result.total == D("0.70")


def test_accepts_an_iterable_and_preserves_paise():
    result = calculate_claim(ClaimLineInput(qty, D("12.35")) for qty in (2, 3))
    assert result.line_totals == (D("24.70"), D("37.05"))
    assert result.total == D("61.75")


def test_empty_calculation_has_zero_total_without_deciding_entry_policy():
    result = calculate_claim([])
    assert result.line_totals == ()
    assert result.total == D("0.00")


def test_amount_fits_numeric_12_2_boundary():
    assert calculate_claim([ClaimLineInput(1, D("9999999999.99"))]).total == D(
        "9999999999.99"
    )


@pytest.mark.parametrize(
    "rate", [D("-1"), D("1.001"), D("NaN"), D("Infinity"), D("10000000000"), 1.0, True]
)
def test_invalid_rates_are_plain_errors(rate):
    with pytest.raises(InvalidInput):
        calculate_claim([ClaimLineInput(5, rate)])


@pytest.mark.parametrize("quantity", [-1, D("NaN"), D("Infinity"), True, 1.5, "5"])
def test_inexact_or_invalid_quantities_are_plain_errors(quantity):
    with pytest.raises(InvalidInput):
        calculate_claim([ClaimLineInput(quantity, D(100))])


@pytest.mark.parametrize(
    "lines",
    [
        [ClaimLineInput(2, D("9999999999.99"))],
        [ClaimLineInput(1, D("9999999999.99")), ClaimLineInput(1, D("0.01"))],
    ],
)
def test_line_or_document_overflow_is_rejected(lines):
    with pytest.raises(InvalidInput):
        calculate_claim(lines)
