"""WP07-B1: bill calculation (BR-03, BR-04, D17)."""

from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.billing.calculator import (
    LineInput,
    calculate_bill,
    calculate_line,
)


def line(quantity: int, rate: str, gst: str = "2.5", **discounts: str) -> LineInput:
    return LineInput(
        quantity,
        Decimal(rate),
        Decimal(gst),
        Decimal(gst),
        **{name: Decimal(value) for name, value in discounts.items()},
    )


def test_line_takes_both_discounts_in_turn_before_tax():
    amounts = calculate_line(
        line(10, "100.00", item_discount_percent="10", discount_percent="5")
    )
    assert (amounts.item_discount, amounts.discount) == (100, 45)
    assert (amounts.taxable, amounts.tax, amounts.total) == (
        855,
        Decimal("42.76"),
        Decimal("897.76"),
    )


def test_cgst_and_sgst_are_rounded_separately_on_each_line():
    # 2.5% of 100.20 is 2.505: each half becomes 2.51, not 5.01 together.
    bill = calculate_bill([line(1, "100.20")] * 2)
    assert (bill.cgst, bill.sgst, bill.tax) == (
        Decimal("5.02"),
        Decimal("5.02"),
        Decimal("10.04"),
    )
    assert bill.amount == Decimal("210.44")


@pytest.mark.parametrize(
    ("rate", "net", "rounding"),
    [("10.50", "11.00", "0.50"), ("10.49", "10.00", "-0.49")],
)
def test_net_is_a_whole_rupee_with_50_paise_going_up(rate, net, rounding):
    bill = calculate_bill([line(1, rate, "0")])
    assert (str(bill.net), str(bill.rounding)) == (net, rounding)


def test_bill_discount_comes_off_before_rounding():
    bill = calculate_bill([line(1, "100.00", "0")], Decimal("0.60"))
    assert (bill.net, bill.rounding) == (99, Decimal("-0.40"))
    with pytest.raises(InvalidInput, match="more than the bill amount"):
        calculate_bill([line(1, "1.00", "0")], Decimal("2.00"))


def test_free_line_has_no_value_and_no_tax():
    assert calculate_line(line(0, "100.00")).total == 0


@pytest.mark.parametrize(
    "wrong",
    [line(-1, "1.00"), line(1, "1.005"), line(1, "1.00", discount_percent="101")],
)
def test_wrong_input_is_refused(wrong):
    with pytest.raises(InvalidInput):
        calculate_line(wrong)
