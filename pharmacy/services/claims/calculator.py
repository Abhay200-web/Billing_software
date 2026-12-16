"""Exact expiry-claim values: quantity times rate, without GST (HANDOFF B25).

This module calculates values only. Batch eligibility, allowed quantities,
claim persistence and company responses belong to the claim service.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, localcontext

from pharmacy.common.errors import InvalidInput
from pharmacy.services.purchase.calculator import money

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class ClaimLineInput:
    """Use the saved purchase rate initially, or the explicitly adjusted rate.

    Exact numeric quantities are accepted by this arithmetic layer; the
    service must enforce the quantity policy once it has been agreed.
    """

    quantity: int | Decimal
    rate: Decimal


@dataclass(frozen=True)
class ClaimAmounts:
    line_totals: tuple[Decimal, ...]
    total: Decimal


def calculate_claim(lines: Iterable[ClaimLineInput]) -> ClaimAmounts:
    """Recalculate from the supplied quantities/rates, with no tax or stock change."""
    totals = []
    for line in lines:
        if isinstance(line.quantity, bool) or not isinstance(
            line.quantity, (int, Decimal)
        ):
            raise InvalidInput(
                "Enter an exact claim quantity as an integer or Decimal."
            )
        quantity = Decimal(line.quantity)
        if not quantity.is_finite() or quantity < 0:
            raise InvalidInput("Enter a finite claim quantity of 0 or more.")
        rate = money(line.rate, "claim rate")
        with localcontext() as context:
            context.prec = max(
                28, len(quantity.as_tuple().digits) + len(rate.as_tuple().digits) + 2
            )
            totals.append(money(quantity * rate, "claim line amount"))
    total = money(sum(totals, ZERO), "claim total")
    return ClaimAmounts(tuple(totals), total)
