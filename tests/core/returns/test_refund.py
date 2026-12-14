"""Aby's partial/full customer refund examples and money/quantity limits."""

from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.returns.refund import calculate_refund

D = Decimal


def test_five_of_one_hundred_refunds_product_price_without_gst():
    refund = calculate_refund(100, 5, D("10000.00"), D("500.00"))
    assert refund.quantity == 5
    assert refund.product_value == D("500.00")
    assert refund.gst_amount == D("0.00")
    assert refund.total == D("500.00")


def test_all_one_hundred_together_refunds_product_and_gst():
    refund = calculate_refund(100, 100, D("10000.00"), D("500.00"))
    assert refund.product_value == D("10000.00")
    assert refund.gst_amount == D("500.00")
    assert refund.total == D("10500.00")


def test_full_return_refunds_original_two_hundred_rupees_including_gst():
    refund = calculate_refund(100, 100, D("190.48"), D("9.52"))
    assert refund.total == D("200.00")


def test_five_then_ninety_five_never_refunds_gst():
    first = calculate_refund(100, 5, D("10000"), D("500"))
    last = calculate_refund(
        100,
        95,
        D("10000"),
        D("500"),
        previously_returned_quantity=5,
        previously_refunded_product_value=first.product_value,
    )
    assert first.total == D("500.00")
    assert last.total == D("9500.00")
    assert first.gst_amount == last.gst_amount == D("0.00")
    assert first.total + last.total == D("10000.00")


def test_final_partial_return_takes_product_rounding_remainder_without_gst():
    first = calculate_refund(3, 1, D("1.00"), D("0.05"))
    second = calculate_refund(
        3,
        1,
        D("1.00"),
        D("0.05"),
        previously_returned_quantity=1,
        previously_refunded_product_value=first.product_value,
    )
    last = calculate_refund(
        3,
        1,
        D("1.00"),
        D("0.05"),
        previously_returned_quantity=2,
        previously_refunded_product_value=first.product_value + second.product_value,
    )
    assert [refund.total for refund in (first, second, last)] == [
        D("0.33"),
        D("0.33"),
        D("0.34"),
    ]
    assert all(refund.gst_amount == D("0") for refund in (first, second, last))


def test_half_paise_is_rounded_up_for_product_value():
    assert calculate_refund(2, 1, D("1.01"), D("0.05")).total == D("0.51")


def test_zero_tax_and_zero_value_are_supported():
    assert calculate_refund(1, 1, D("10"), D("0")).total == D("10.00")
    assert calculate_refund(2, 1, D("0"), D("0")).total == D("0.00")


@pytest.mark.parametrize(
    ("purchased", "returned", "previous"),
    [
        (0, 1, 0),
        (100, 0, 0),
        (100, 101, 0),
        (100, 96, 5),
        (100, 1, 100),
        (-1, 1, 0),
        (True, 1, 0),
        (100, True, 0),
        (100, 1.5, 0),
        (100, 1, -1),
        (100, 1, True),
    ],
)
def test_invalid_quantities_are_refused(purchased, returned, previous):
    with pytest.raises(InvalidInput):
        calculate_refund(
            purchased,
            returned,
            D("10000"),
            D("500"),
            previously_returned_quantity=previous,
        )


@pytest.mark.parametrize(
    "value", [D("-1"), D("1.001"), D("NaN"), D("Infinity"), 1.1, True]
)
@pytest.mark.parametrize(
    "field", ["product_value", "gst_amount", "previously_refunded_product_value"]
)
def test_invalid_money_is_refused(value, field):
    arguments = {
        "product_value": D("10000"),
        "gst_amount": D("500"),
        "previously_refunded_product_value": D("0"),
    }
    arguments[field] = value
    with pytest.raises(InvalidInput):
        calculate_refund(100, 5, previously_returned_quantity=5, **arguments)


def test_refund_cannot_exceed_original_product_value():
    with pytest.raises(InvalidInput, match="exceed"):
        calculate_refund(
            100,
            5,
            D("100"),
            D("5"),
            previously_returned_quantity=5,
            previously_refunded_product_value=D("100.01"),
        )


def test_refund_history_requires_returned_quantity():
    with pytest.raises(InvalidInput, match="earlier returned quantity"):
        calculate_refund(
            100, 5, D("100"), D("5"), previously_refunded_product_value=D("1")
        )
