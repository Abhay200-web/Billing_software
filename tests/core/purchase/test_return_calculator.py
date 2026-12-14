"""Independent worked allocations for the approved provisional return policy."""

from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.purchase.calculator import LineAmounts
from pharmacy.services.purchase.return_calculator import (
    EMPTY,
    ReturnLineAmounts,
    calculate_return_line,
)

D = Decimal


def amounts(gross, discount, cgst, sgst, igst):
    gross, discount, cgst, sgst, igst = map(D, (gross, discount, cgst, sgst, igst))
    return ReturnLineAmounts(gross, discount, gross - discount, cgst, sgst, igst)


def test_half_paise_rounds_up_and_final_component_takes_remainder():
    source = amounts("2.00", "0.01", "0.01", "0.01", "0")
    first = calculate_return_line(source, 2, 1)
    assert first == amounts("1.00", "0.01", "0.01", "0.01", "0")
    last = calculate_return_line(source, 2, 1, 1, first)
    assert last == amounts("1.00", "0.00", "0.00", "0.00", "0")
    assert first.total + last.total == source.total


def test_rounding_cannot_allocate_more_than_the_original_discount_or_tax():
    source = amounts("0.04", "0.02", "0.02", "0.02", "0")
    already = amounts("0.02", "0.02", "0.02", "0.02", "0")
    assert calculate_return_line(source, 4, 1, 2, already) == amounts(
        "0.01", "0", "0", "0", "0"
    )


def test_full_return_preserves_every_original_component():
    source = amounts("233.45", "11.67", "5.54", "5.54", "0")
    assert calculate_return_line(source, 7, 7) == source
    assert calculate_return_line(source, 7, 0) == EMPTY
    assert calculate_return_line(EMPTY, 0, 0) == EMPTY


def test_igst_partial_return_uses_saved_amount_and_not_a_current_tax_rate():
    source = amounts("233.45", "11.67", "0", "0", "11.09")
    result = calculate_return_line(source, 7, 2)
    assert result == amounts("66.70", "3.33", "0", "0", "3.17")
    assert result.total == D("63.37")


def test_return_excludes_gst_without_changing_purchase_calculation():
    purchase = LineAmounts(D("500"), D("0"), D("500"), D("12.50"), D("12.50"), D("0"))
    result = calculate_return_line(purchase, 5, 5)
    assert purchase.total == D("525.00")
    assert result.total == D("500.00")
    assert (result.cgst, result.sgst, result.igst) == (D("12.50"), D("12.50"), D("0"))


@pytest.mark.parametrize(
    ("original", "quantity", "previous"),
    [(1, 2, 0), (1, 1, 1), (3, -1, 0), (True, 1, 0), (3, 1, -1)],
)
def test_invalid_quantities_raise_plain_errors(original, quantity, previous):
    with pytest.raises(InvalidInput):
        calculate_return_line(
            amounts("1", "0", "0", "0", "0"), original, quantity, previous
        )


def test_previous_component_cannot_exceed_saved_amount():
    with pytest.raises(InvalidInput, match="earlier returns"):
        calculate_return_line(
            amounts("1", "0", "0", "0", "0"),
            2,
            1,
            1,
            amounts("1.01", "0", "0", "0", "0"),
        )
