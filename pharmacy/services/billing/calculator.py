"""Bill calculation (WP07-B1, BR-03, BR-04, D17).

Only arithmetic: nothing is read from or saved to the database. All money is
in rupees as Decimal.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import percentage, round_rupees, round_to_whole_rupee

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class LineInput:
    """One bill line. quantity is the paid quantity: a free line has 0, so it
    has no value and no tax. The tax rates come from tax_for_code()."""

    quantity: int
    rate: Decimal
    cgst_percent: Decimal
    sgst_percent: Decimal
    item_discount_percent: Decimal = Decimal(0)
    discount_percent: Decimal = Decimal(0)


@dataclass(frozen=True)
class LineAmounts:
    gross: Decimal
    item_discount: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal

    @property
    def tax(self) -> Decimal:
        return self.cgst + self.sgst

    @property
    def total(self) -> Decimal:
        return self.taxable + self.tax


@dataclass(frozen=True)
class BillAmounts:
    lines: list[LineAmounts]
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    bill_discount: Decimal
    rounding: Decimal  # added to reach a whole rupee; it can be less than 0
    net: Decimal

    @property
    def tax(self) -> Decimal:
        return self.cgst + self.sgst

    @property
    def amount(self) -> Decimal:
        """Taxable value plus tax, before the bill discount."""
        return self.taxable + self.tax


def calculate_line(line: LineInput) -> LineAmounts:
    """BR-03: the item discount, then the line discount on what is left, then
    CGST and SGST, each rounded on its own."""
    if not isinstance(line.quantity, int) or line.quantity < 0:
        raise InvalidInput("Enter a whole quantity of 0 or more.")
    rate = _amount(line.rate, "rate")
    for value in (
        line.cgst_percent,
        line.sgst_percent,
        line.item_discount_percent,
        line.discount_percent,
    ):
        if not 0 <= value <= 100:
            raise InvalidInput("A percentage must be from 0 to 100.")

    gross = round_rupees(line.quantity * rate)
    item_discount = percentage(gross, line.item_discount_percent)
    discount = percentage(gross - item_discount, line.discount_percent)
    taxable = gross - item_discount - discount
    return LineAmounts(
        gross=gross,
        item_discount=item_discount,
        discount=discount,
        taxable=taxable,
        cgst=percentage(taxable, line.cgst_percent),
        sgst=percentage(taxable, line.sgst_percent),
    )


def calculate_bill(
    lines: Iterable[LineInput], bill_discount: Decimal = _ZERO
) -> BillAmounts:
    """BR-04: add the lines, take off the bill discount (an amount in rupees),
    and round to a whole rupee."""
    amounts = [calculate_line(line) for line in lines]
    taxable = sum((line.taxable for line in amounts), _ZERO)
    cgst = sum((line.cgst for line in amounts), _ZERO)
    sgst = sum((line.sgst for line in amounts), _ZERO)
    bill_discount = _amount(bill_discount, "bill discount")
    exact = taxable + cgst + sgst - bill_discount
    if exact < 0:
        raise InvalidInput("The bill discount is more than the bill amount.")
    net = round_to_whole_rupee(exact)
    return BillAmounts(
        lines=amounts,
        taxable=taxable,
        cgst=cgst,
        sgst=sgst,
        bill_discount=bill_discount,
        rounding=net - exact,
        net=net,
    )


def _amount(value: Decimal, label: str) -> Decimal:
    """Refuse a wrong amount. It is never rounded without the user knowing."""
    rounded = round_rupees(value)
    if rounded != value:
        raise InvalidInput(f"The {label} can have at most 2 decimals.")
    if rounded < 0:
        raise InvalidInput(f"The {label} cannot be less than 0.")
    return rounded
