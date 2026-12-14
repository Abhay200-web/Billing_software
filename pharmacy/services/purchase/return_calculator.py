"""Allocate saved purchase amounts to returns (HANDOFF B16 and Aby's approval).

The fixed-discount allocation remains provisional pending the accountant.
Every saved component is capped at its unreturned balance; the last paid
quantity takes the remainder. Free quantities carry no value or tax.
The return value excludes GST; allocated tax components are reference data.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import round_rupees
from pharmacy.services.purchase.calculator import LineAmounts, money

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class ReturnLineAmounts(LineAmounts):
    """Aby's product-only return value, after discount and excluding GST."""

    @property
    def total(self) -> Decimal:
        return self.taxable


EMPTY = ReturnLineAmounts(ZERO, ZERO, ZERO, ZERO, ZERO, ZERO)


def calculate_return_line(
    source: LineAmounts,
    original_quantity: int,
    quantity: int,
    previous_quantity: int = 0,
    previous: LineAmounts = EMPTY,
) -> ReturnLineAmounts:
    for value in (original_quantity, quantity, previous_quantity):
        if type(value) is not int or value < 0:
            raise InvalidInput("Enter whole return quantities of 0 or more.")
    if quantity + previous_quantity > original_quantity:
        raise InvalidInput("The return exceeds the purchase quantity still available.")
    if quantity == 0:
        return EMPTY
    components = {}
    for name in ("gross", "discount", "cgst", "sgst", "igst"):
        original = money(getattr(source, name), name)
        remaining = original - money(getattr(previous, name), name)
        if remaining < ZERO:
            raise InvalidInput("The earlier returns exceed the saved purchase amount.")
        if quantity + previous_quantity == original_quantity:
            allocated = remaining
        else:
            with localcontext() as context:
                context.prec = 60
                allocated = min(
                    round_rupees(original * quantity / original_quantity), remaining
                )
        components[name] = allocated
    taxable = components["gross"] - components["discount"]
    if taxable < ZERO:
        raise InvalidInput("The return discount exceeds the returned goods value.")
    return ReturnLineAmounts(taxable=taxable, **components)
