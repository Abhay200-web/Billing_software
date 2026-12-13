"""Purchase arithmetic: HANDOFF B12, tax-exclusive rates and line discounts."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import percentage, round_rupees
from pharmacy.services.masters.taxes import TaxRates

ZERO = Decimal("0.00")
MAX_AMOUNT = Decimal("9999999999.99")
# ASSUMPTION B12: approved for implementation; accountant confirmation pending.
MAX_ROUNDING_ADJUSTMENT = Decimal("1.00")


class TaxMode(StrEnum):
    CGST_SGST = "cgst_sgst"
    IGST = "igst"


class DiscountKind(StrEnum):
    PERCENT = "percent"
    AMOUNT = "amount"


@dataclass(frozen=True)
class LineInput:
    quantity: int
    rate: Decimal
    rates: TaxRates
    discount_kind: DiscountKind = DiscountKind.PERCENT
    discount_value: Decimal = ZERO


@dataclass(frozen=True)
class LineAmounts:
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal

    @property
    def total(self) -> Decimal:
        return self.taxable + self.cgst + self.sgst + self.igst


@dataclass(frozen=True)
class PurchaseAmounts:
    lines: list[LineAmounts]
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    other_charges: Decimal
    calculated_total: Decimal
    rounding: Decimal
    net: Decimal


def money(value: Decimal, label: str) -> Decimal:
    """Validate a storable, nonnegative rupee amount without silently rounding."""
    rounded = round_rupees(value)
    if rounded != Decimal(value):
        raise InvalidInput(f"The {label} can have at most 2 decimals.")
    if not ZERO <= rounded <= MAX_AMOUNT:
        raise InvalidInput(f"The {label} must be from 0 to {MAX_AMOUNT}.")
    return rounded


def tax_mode(value: TaxMode) -> TaxMode:
    try:
        return TaxMode(value)
    except (TypeError, ValueError) as error:
        raise InvalidInput("Choose CGST + SGST or IGST.") from error


def discount_kind(value: DiscountKind) -> DiscountKind:
    try:
        return DiscountKind(value)
    except (TypeError, ValueError) as error:
        raise InvalidInput("Choose a percentage or fixed amount discount.") from error


def calculate_line(line: LineInput, mode: TaxMode) -> LineAmounts:
    mode = tax_mode(mode)
    kind = discount_kind(line.discount_kind)
    if type(line.quantity) is not int or line.quantity < 0:
        raise InvalidInput("Enter a whole paid quantity of 0 or more.")
    rate = money(line.rate, "purchase rate")
    gross = money(line.quantity * rate, "line amount")
    value = money(line.discount_value, "discount")
    if kind is DiscountKind.PERCENT and value > 100:
        raise InvalidInput("The discount percentage must be from 0 to 100.")
    discount = percentage(gross, value) if kind is DiscountKind.PERCENT else value
    if discount > gross:
        raise InvalidInput("The discount is more than the line amount.")
    rates = []
    for rate_value in (line.rates.cgst, line.rates.sgst, line.rates.igst):
        checked = money(rate_value, "tax percentage")
        if checked > 100:
            raise InvalidInput("A tax percentage must be from 0 to 100.")
        rates.append(checked)
    taxable = gross - discount
    return LineAmounts(
        gross,
        discount,
        taxable,
        percentage(taxable, rates[0]) if mode is TaxMode.CGST_SGST else ZERO,
        percentage(taxable, rates[1]) if mode is TaxMode.CGST_SGST else ZERO,
        percentage(taxable, rates[2]) if mode is TaxMode.IGST else ZERO,
    )


def calculate_purchase(
    lines: Iterable[LineInput],
    mode: TaxMode,
    supplier_total: Decimal,
    other_charges: Decimal = ZERO,
) -> PurchaseAmounts:
    mode = tax_mode(mode)
    amounts = [calculate_line(line, mode) for line in lines]
    if not amounts:
        raise InvalidInput("Add at least one purchase item.")
    totals = {
        name: money(sum((getattr(line, name) for line in amounts), ZERO), name)
        for name in ("gross", "discount", "taxable", "cgst", "sgst", "igst")
    }
    other_charges = money(other_charges, "other charges")
    calculated = money(
        totals["taxable"]
        + totals["cgst"]
        + totals["sgst"]
        + totals["igst"]
        + other_charges,
        "calculated invoice total",
    )
    supplier_total = money(supplier_total, "supplier invoice total")
    rounding = supplier_total - calculated
    if abs(rounding) > MAX_ROUNDING_ADJUSTMENT:
        raise InvalidInput(
            f"The supplier invoice differs by Rs {rounding}; "
            f"only up to Rs {MAX_ROUNDING_ADJUSTMENT} is allowed. Correct the purchase lines."
        )
    return PurchaseAmounts(
        lines=amounts,
        **totals,
        other_charges=other_charges,
        calculated_total=calculated,
        rounding=rounding,
        net=supplier_total,
    )
