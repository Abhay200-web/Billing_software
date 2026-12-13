"""Independent expected purchase arithmetic from HANDOFF B12."""

from dataclasses import replace
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.masters.taxes import TaxRates
from pharmacy.services.purchase.calculator import (
    DiscountKind,
    LineInput,
    TaxMode,
    calculate_line,
    calculate_purchase,
)

D = Decimal
RATES = TaxRates(D("2.50"), D("2.50"), D("5.00"))
LINE = LineInput(7, D("33.35"), RATES, discount_value=D("5.00"))


@pytest.mark.parametrize(
    "mode,cgst,sgst,igst,total,rounding",
    [
        (TaxMode.CGST_SGST, "5.54", "5.54", "0.00", "232.86", "0.14"),
        (TaxMode.IGST, "0.00", "0.00", "11.09", "232.87", "0.13"),
    ],
)
def test_abhays_worked_example(mode, cgst, sgst, igst, total, rounding):
    result = calculate_purchase([LINE], mode, D("233.00"))
    line = result.lines[0]
    assert (line.gross, line.discount, line.taxable) == (
        D("233.45"),
        D("11.67"),
        D("221.78"),
    )
    assert (line.cgst, line.sgst, line.igst, line.total) == tuple(
        map(D, [cgst, sgst, igst, total])
    )
    assert result.calculated_total == D(total)
    assert result.rounding == D(rounding)
    assert result.net == D("233.00")


@pytest.mark.parametrize("mode", list(TaxMode))
def test_abys_eighteen_percent_example(mode):
    line = LineInput(
        100, D("100.00"), TaxRates(D("9"), D("9"), D("18")), discount_value=D("10")
    )
    result = calculate_purchase([line], mode, D("10620.00"))
    assert (result.gross, result.discount, result.taxable) == (
        D("10000"),
        D("1000"),
        D("9000"),
    )
    assert result.cgst + result.sgst + result.igst == D("1620")
    assert result.rounding == D("0.00")


def test_discount_and_tax_half_up_and_line_rounding():
    result = calculate_line(
        replace(LINE, quantity=1, rate=D("233.50")), TaxMode.CGST_SGST
    )
    assert result.discount == D("11.68")
    half = LineInput(1, D("100.20"), RATES)
    bill = calculate_purchase([half, half], TaxMode.CGST_SGST, D("210.44"))
    assert (bill.cgst, bill.sgst, bill.rounding) == (D("5.02"), D("5.02"), D("0.00"))
    assert bill.net == D("210.44")  # retain paise, no sales whole-rupee rounding


def test_fixed_discount_is_taken_before_gst_and_other_charges_after():
    line = replace(
        LINE,
        quantity=1,
        rate=D("100"),
        discount_kind=DiscountKind.AMOUNT,
        discount_value=D("10"),
    )
    result = calculate_purchase([line], TaxMode.CGST_SGST, D("99.50"), D("5"))
    assert (result.discount, result.taxable, result.cgst, result.sgst) == (
        D("10"),
        D("90"),
        D("2.25"),
        D("2.25"),
    )
    assert (result.other_charges, result.calculated_total, result.rounding) == (
        D("5"),
        D("99.50"),
        D("0"),
    )


@pytest.mark.parametrize(
    "supplier_total,adjustment", [("231.86", "-1.00"), ("233.86", "1.00")]
)
def test_both_one_rupee_boundaries_are_allowed(supplier_total, adjustment):
    result = calculate_purchase([LINE], TaxMode.CGST_SGST, D(supplier_total))
    assert result.rounding == D(adjustment)


@pytest.mark.parametrize("supplier_total", ["231.85", "233.87"])
def test_difference_over_one_rupee_is_refused(supplier_total):
    with pytest.raises(InvalidInput, match="differs"):
        calculate_purchase([LINE], TaxMode.CGST_SGST, D(supplier_total))


def test_free_paid_quantity_zero_has_no_value_or_tax():
    result = calculate_line(replace(LINE, quantity=0), TaxMode.IGST)
    assert (
        result.gross,
        result.discount,
        result.taxable,
        result.igst,
        result.total,
    ) == (D("0"),) * 5


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": -1},
        {"quantity": True},
        {"quantity": D("1.5")},
        {"rate": D("-1")},
        {"rate": D("1.005")},
        {"rate": D("NaN")},
        {"rate": D("Infinity")},
        {"rate": True},
        {"rate": 1.5},
        {"discount_value": D("-1")},
        {"discount_value": D("101")},
        {"discount_kind": "bad"},
        {"discount_kind": None},
        {"discount_kind": DiscountKind.AMOUNT, "discount_value": D("233.46")},
        {"rates": TaxRates(D("101"), D("0"), D("0"))},
        {"rates": TaxRates(D("0"), D("-1"), D("0"))},
        {"rates": TaxRates(D("0"), D("0"), D("NaN"))},
        {"quantity": 10**20},
    ],
)
def test_invalid_line_inputs_are_refused(changes):
    with pytest.raises(InvalidInput):
        calculate_line(replace(LINE, **changes), TaxMode.CGST_SGST)


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": "bad"},
        {"mode": None},
        {"lines": []},
        {"supplier_total": D("-1")},
        {"supplier_total": D("1.005")},
        {"supplier_total": D("NaN")},
        {"other_charges": D("-1")},
        {"other_charges": D("10000000000")},
    ],
)
def test_invalid_invoice_inputs_are_refused(changes):
    arguments = {"lines": [LINE], "mode": TaxMode.CGST_SGST, "supplier_total": D("233")}
    with pytest.raises(InvalidInput):
        calculate_purchase(**(arguments | changes))
