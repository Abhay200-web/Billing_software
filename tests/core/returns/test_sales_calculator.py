"""WP08-B1 whole-bill GST eligibility and saved-discount allocation."""

from dataclasses import replace
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.returns.sales_calculator import (
    ReturnHistory,
    ReturnQuantity,
    SoldLine,
    calculate_return,
)

D = Decimal
ZERO = D("0.00")


def sold(key=1, quantity=1, value="100", cgst="2.50", sgst="2.50", free=0):
    return SoldLine(key, quantity, free, D(value), D(cgst), D(sgst))


def test_sixty_forty_items_share_ten_rupee_discount_as_six_and_four():
    lines = [
        sold(1, value="60", cgst="1.50", sgst="1.50"),
        sold(2, value="40", cgst="1", sgst="1"),
    ]
    a = calculate_return(lines, [ReturnQuantity(1, 1)], bill_discount=D(10))
    b = calculate_return(lines, [ReturnQuantity(2, 1)], bill_discount=D(10))
    assert (a.net, b.net) == (D(54), D(36))
    assert not a.full_bill and not b.full_bill
    together = calculate_return(
        lines, [ReturnQuantity(1, 1), ReturnQuantity(2, 1)], bill_discount=D(10)
    )
    assert together.full_bill
    assert together.product_value == D(90)
    assert together.net == D(95)


def test_full_single_line_is_partial_bill_even_when_product_is_split_over_batches():
    # Two saved lines can represent the same product split over two batches.
    lines = [
        sold(1, quantity=2, value="200", cgst="5", sgst="5"),
        sold(2, quantity=3, value="300", cgst="7.50", sgst="7.50"),
    ]
    result = calculate_return(lines, [ReturnQuantity(1, 2)])
    assert result.net == D(200)
    assert result.cgst == result.sgst == ZERO
    result = calculate_return(lines, [ReturnQuantity(2, 3), ReturnQuantity(1, 2)])
    assert result.net == D(525)
    assert result.full_bill


def test_split_returns_never_catch_up_gst():
    lines = [sold(quantity=100, value="1000", cgst="25", sgst="25")]
    first = calculate_return(lines, [ReturnQuantity(1, 5)])
    second = calculate_return(
        lines,
        [ReturnQuantity(1, 95)],
        previous=[ReturnHistory(1, 5, 0, first.product_value)],
    )
    assert (first.net, second.net) == (D(50), D(950))
    assert not second.full_bill
    assert first.net + second.net == D(1000)
    assert calculate_return(lines, [ReturnQuantity(1, 100)]).net == D(1050)


def test_free_pieces_have_no_money_and_are_required_for_whole_bill_gst():
    lines = [
        sold(quantity=2, free=1, value="200", cgst="5", sgst="5"),
        sold(2, quantity=0, free=3, value="0", cgst="0", sgst="0"),
    ]
    free = calculate_return(lines, [ReturnQuantity(1, 0, 1), ReturnQuantity(2, 0, 3)])
    assert free.net == ZERO
    assert not free.full_bill
    paid = calculate_return(lines, [ReturnQuantity(1, 2)])
    assert paid.net == D(200)
    full = calculate_return(lines, [ReturnQuantity(1, 2, 1), ReturnQuantity(2, 0, 3)])
    assert full.full_bill and full.net == D(210)
    earlier_free = [ReturnHistory(1, 0, 1, ZERO), ReturnHistory(2, 0, 3, ZERO)]
    assert calculate_return(
        lines, [ReturnQuantity(1, 2)], previous=earlier_free
    ).net == D(200)


@pytest.mark.parametrize("rounding", [D("0.01"), D("-0.01"), ZERO])
def test_discount_rounding_and_partial_returns_conserve_paise(rounding):
    lines = [
        sold(1, quantity=3, value="1", cgst="0", sgst="0"),
        sold(2, quantity=3, value="1", cgst="0", sgst="0"),
        sold(3, quantity=3, value="1", cgst="0", sgst="0"),
    ]
    options = {"bill_discount": D("0.02"), "rounding": rounding}
    full = calculate_return(lines, [ReturnQuantity(i, 3) for i in (1, 2, 3)], **options)
    assert full.net == D("2.98") + rounding
    history = []
    total = ZERO
    for key in (1, 2, 3):
        for _ in range(3):
            result = calculate_return(
                lines, [ReturnQuantity(key, 1)], previous=history, **options
            )
            total += result.net
            history.append(ReturnHistory(key, 1, 0, result.product_value))
    assert total == full.net
    # First two lines take 0.01 discount each. Last takes the rounding remainder.
    assert [line.product_value for line in full.lines] == [
        D("0.99"),
        D("0.99"),
        D(1) + rounding,
    ]


@pytest.mark.parametrize(
    ("paid", "free"),
    [(0, 0), (-1, 0), (True, 0), (1.5, 0), ("1", 0), (1, -1), (0, True), (2**63, 0)],
)
def test_invalid_quantities(paid, free):
    with pytest.raises(InvalidInput):
        calculate_return([sold()], [ReturnQuantity(1, paid, free)])


@pytest.mark.parametrize(
    "items",
    [
        [],
        [ReturnQuantity(999, 1)],
        [ReturnQuantity(1, 1), ReturnQuantity(1, 1)],
        [ReturnQuantity(1, 2)],
        [ReturnQuantity(1, 0, 1)],
    ],
)
def test_invalid_selection_and_over_returns(items):
    with pytest.raises(InvalidInput):
        calculate_return([sold()], items)


@pytest.mark.parametrize(
    "history",
    [
        [ReturnHistory(999, 1, 0, ZERO)],
        [ReturnHistory(1, 2, 0, D(100))],
        [ReturnHistory(1, 0, 1, ZERO)],
        [ReturnHistory(1, 1, 0, D(101))],
        [ReturnHistory(1, 0, 1, D(1))],
        [ReturnHistory(1, 1, 0, D("0.001"))],
    ],
)
def test_invalid_history_is_refused(history):
    with pytest.raises(InvalidInput):
        calculate_return([sold()], [ReturnQuantity(1, 1)], previous=history)


def test_previously_returned_paid_and_free_quantities_are_limited_separately():
    lines = [sold(quantity=3, free=2, value="300")]
    earlier = [ReturnHistory(1, 2, 1, D(200))]
    with pytest.raises(InvalidInput, match="quantity still available"):
        calculate_return(lines, [ReturnQuantity(1, 2)], previous=earlier)
    with pytest.raises(InvalidInput, match="quantity still available"):
        calculate_return(lines, [ReturnQuantity(1, 0, 2)], previous=earlier)
    result = calculate_return(lines, [ReturnQuantity(1, 1, 1)], previous=earlier)
    assert result.net == D(100)


@pytest.mark.parametrize("discount", [D(-1), D("0.001"), D("NaN"), 1.0])
def test_invalid_discount(discount):
    with pytest.raises(InvalidInput):
        calculate_return([sold()], [ReturnQuantity(1, 1)], bill_discount=discount)


def test_negative_product_values_need_review():
    with pytest.raises(InvalidInput, match="review"):
        calculate_return([sold()], [ReturnQuantity(1, 1)], bill_discount=D(103))


def test_free_only_bill_can_be_returned_without_money():
    line = sold(quantity=0, free=3, value="0", cgst="0", sgst="0")
    result = calculate_return([line], [ReturnQuantity(1, 0, 3)])
    assert result.full_bill and result.net == ZERO
    with pytest.raises(InvalidInput, match="review"):
        calculate_return([line], [ReturnQuantity(1, 0, 3)], rounding=D("0.01"))


def test_original_saved_values_are_not_mutated():
    original = sold()
    before = replace(original)
    calculate_return([original], [ReturnQuantity(1, 1)], bill_discount=D(10))
    assert original == before
