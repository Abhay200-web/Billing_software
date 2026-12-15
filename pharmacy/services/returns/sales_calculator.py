"""Saved-bill return valuation, using the rules agreed in HANDOFF WP08-B1."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import round_rupees
from pharmacy.services.purchase.calculator import money
from pharmacy.services.returns.refund import calculate_refund

ZERO = Decimal("0.00")
MAX_QUANTITY = 2**63 - 1


@dataclass(frozen=True)
class SoldLine:
    """Original saved bill values; never current batch prices or tax rates."""

    bill_line_id: int
    quantity: int
    free_quantity: int
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal


@dataclass(frozen=True)
class ReturnQuantity:
    bill_line_id: int
    quantity: int
    free_quantity: int = 0


@dataclass(frozen=True)
class ReturnHistory:
    """One earlier active return line; cancelled returns must be excluded."""

    bill_line_id: int
    quantity: int
    free_quantity: int
    product_value: Decimal


@dataclass(frozen=True)
class ReturnLineAmounts:
    bill_line_id: int
    quantity: int
    free_quantity: int
    product_value: Decimal
    cgst: Decimal
    sgst: Decimal

    @property
    def total(self) -> Decimal:
        return self.product_value + self.cgst + self.sgst


@dataclass(frozen=True)
class ReturnAmounts:
    lines: tuple[ReturnLineAmounts, ...]
    full_bill: bool
    product_value: Decimal
    cgst: Decimal
    sgst: Decimal

    @property
    def net(self) -> Decimal:
        return self.product_value + self.cgst + self.sgst


def calculate_return(
    sold: Sequence[SoldLine],
    items: Sequence[ReturnQuantity],
    *,
    bill_discount: Decimal = ZERO,
    rounding: Decimal = ZERO,
    previous: Sequence[ReturnHistory] = (),
) -> ReturnAmounts:
    """Refund GST only for the entire original bill returned in one visit.

    Split bill discount/rounding by saved taxable value, with the last paid
    line taking any remaining paise. Free pieces carry no money. Earlier
    active returns limit paid and free quantities independently.
    """
    if not sold or not items:
        raise InvalidInput("Choose at least one original bill item to return.")
    sources = {}
    for line in sold:
        if line.bill_line_id in sources:
            raise InvalidInput("The original bill includes the same line twice.")
        _quantities(line.quantity, line.free_quantity)
        for label in ("taxable", "cgst", "sgst"):
            money(getattr(line, label), f"saved {label}")
        if line.quantity == 0 and (line.taxable or line.cgst or line.sgst):
            raise InvalidInput("A free-only bill line must have no value or tax.")
        sources[line.bill_line_id] = line
    selected = {}
    for item in items:
        if item.bill_line_id not in sources:
            raise InvalidInput("That item does not belong to the original bill.")
        if item.bill_line_id in selected:
            raise InvalidInput("Choose each original bill item only once.")
        _quantities(item.quantity, item.free_quantity)
        selected[item.bill_line_id] = item

    products = _product_values(sold, bill_discount, rounding)
    history = {key: [0, 0, ZERO] for key in sources}
    for earlier in previous:
        if earlier.bill_line_id not in sources:
            raise InvalidInput("Earlier return history does not belong to this bill.")
        _quantities(earlier.quantity, earlier.free_quantity)
        value = money(earlier.product_value, "earlier product refund")
        if earlier.quantity == 0 and value:
            raise InvalidInput("A free-only return must have no refund value.")
        totals = history[earlier.bill_line_id]
        totals[0] += earlier.quantity
        totals[1] += earlier.free_quantity
        totals[2] += value
    for key, (paid, free, value) in history.items():
        line = sources[key]
        if paid > line.quantity or free > line.free_quantity or value > products[key]:
            raise InvalidInput(
                "Earlier returns exceed the original bill quantities or value."
            )
        if paid == 0 and value:
            raise InvalidInput(
                "Earlier refund value requires an earlier paid quantity."
            )

    full_bill = (
        not previous
        and len(selected) == len(sources)
        and all(
            selected[key].quantity == line.quantity
            and selected[key].free_quantity == line.free_quantity
            for key, line in sources.items()
        )
    )
    amounts = []
    for item in items:
        source = sources[item.bill_line_id]
        paid, free, value = history[item.bill_line_id]
        if (
            item.quantity + paid > source.quantity
            or item.free_quantity + free > source.free_quantity
        ):
            raise InvalidInput(
                "The return exceeds the paid or free quantity still available from the bill."
            )
        product_value = ZERO
        if item.quantity:
            # Whole-bill eligibility is decided above, across every product/batch.
            product_value = calculate_refund(
                source.quantity,
                item.quantity,
                products[item.bill_line_id],
                ZERO,
                previously_returned_quantity=paid,
                previously_refunded_product_value=value,
            ).product_value
        amounts.append(
            ReturnLineAmounts(
                item.bill_line_id,
                item.quantity,
                item.free_quantity,
                product_value,
                source.cgst if full_bill else ZERO,
                source.sgst if full_bill else ZERO,
            )
        )
    totals = [
        money(sum((getattr(line, name) for line in amounts), ZERO), name)
        for name in ("product_value", "cgst", "sgst")
    ]
    result = ReturnAmounts(tuple(amounts), full_bill, *totals)
    money(result.net, "return total")
    return result


def _quantities(paid: int, free: int) -> None:
    if any(
        type(value) is not int or not 0 <= value <= MAX_QUANTITY
        for value in (paid, free)
    ):
        raise InvalidInput("Enter whole paid and free quantities of 0 or more.")
    if not 0 < paid + free <= MAX_QUANTITY:
        raise InvalidInput(
            "Enter a paid or free quantity greater than 0 within the supported range."
        )


def _product_values(
    sold: Sequence[SoldLine], discount: Decimal, rounding: Decimal
) -> dict[int, Decimal]:
    discount = money(discount, "bill discount")
    checked_rounding = round_rupees(rounding)
    if checked_rounding != Decimal(rounding):
        raise InvalidInput("The saved rounding can have at most 2 decimals.")
    money(abs(checked_rounding), "saved rounding")
    total = money(sum((line.taxable for line in sold), ZERO), "bill taxable value")
    eligible = [line for line in sold if line.taxable > ZERO]
    values = dict.fromkeys((line.bill_line_id for line in sold), ZERO)
    if not eligible:
        if discount or checked_rounding:
            raise InvalidInput(
                "This bill's discount or rounding needs review before returning it."
            )
        return values
    discount_left, rounding_left = discount, checked_rounding
    for index, line in enumerate(eligible):
        if index == len(eligible) - 1:
            part_discount, part_rounding = discount_left, rounding_left
        else:
            with localcontext() as context:
                context.prec = 50
                part_discount = min(
                    round_rupees(discount * line.taxable / total), discount_left
                )
                part_rounding = round_rupees(checked_rounding * line.taxable / total)
                part_rounding = (
                    min(part_rounding, rounding_left)
                    if checked_rounding >= ZERO
                    else max(part_rounding, rounding_left)
                )
        value = line.taxable - part_discount + part_rounding
        if value < ZERO:
            raise InvalidInput(
                "This bill's discount or rounding leaves a negative product value. Ask for review before returning it."
            )
        values[line.bill_line_id] = money(value, "discounted product value")
        discount_left -= part_discount
        rounding_left -= part_rounding
    return values
