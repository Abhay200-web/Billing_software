"""Customer refund policy approved by Aby: GST only on a full single return.

The caller supplies the original saved product value after discounts and
the GST paid for those same units. Earlier active returns count towards
the quantity/value limits, but never make a later partial return GST-eligible.
This calculation does not save documents, move stock or pay cash.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import round_rupees

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class RefundAmounts:
    quantity: int
    product_value: Decimal
    gst_amount: Decimal

    @property
    def total(self) -> Decimal:
        return self.product_value + self.gst_amount


def calculate_refund(
    purchased_quantity: int,
    returned_quantity: int,
    product_value: Decimal,
    gst_amount: Decimal,
    *,
    previously_returned_quantity: int = 0,
    previously_refunded_product_value: Decimal = ZERO,
) -> RefundAmounts:
    """Full single return: product value plus GST; every partial return: no GST.

    Supply history from active returns of the same original sale quantity.
    The final partial return takes the product-value rounding remainder only.
    """
    for quantity in (
        purchased_quantity,
        returned_quantity,
        previously_returned_quantity,
    ):
        if type(quantity) is not int or quantity < 0:
            raise InvalidInput("Enter whole quantities of 0 or more.")
    if purchased_quantity == 0 or returned_quantity == 0:
        raise InvalidInput(
            "The purchased and returned quantities must be greater than 0."
        )
    if previously_returned_quantity + returned_quantity > purchased_quantity:
        raise InvalidInput(
            "The return exceeds the quantity still available from the sale."
        )
    original_product = _saved_money(product_value, "original product value")
    original_gst = _saved_money(gst_amount, "original GST amount")
    previous_product = _saved_money(
        previously_refunded_product_value, "earlier product refunds"
    )
    if previous_product > original_product:
        raise InvalidInput("Earlier product refunds exceed the original product value.")
    if previously_returned_quantity == 0 and previous_product != ZERO:
        raise InvalidInput(
            "Earlier refund value requires an earlier returned quantity."
        )
    remaining_product = original_product - previous_product
    if returned_quantity + previously_returned_quantity == purchased_quantity:
        product_refund = remaining_product
    else:
        with localcontext() as context:
            context.prec = max(
                28,
                len(str(purchased_quantity))
                + len(original_product.as_tuple().digits)
                + 10,
            )
            product_refund = min(
                round_rupees(original_product * returned_quantity / purchased_quantity),
                remaining_product,
            )
    full_single_return = (
        previously_returned_quantity == 0 and returned_quantity == purchased_quantity
    )
    return RefundAmounts(
        returned_quantity, product_refund, original_gst if full_single_return else ZERO
    )


def _saved_money(value: Decimal, label: str) -> Decimal:
    checked = round_rupees(value)
    if checked != Decimal(value) or checked < ZERO:
        raise InvalidInput(
            f"The {label} must be a nonnegative rupee amount with at most 2 decimals."
        )
    return checked
