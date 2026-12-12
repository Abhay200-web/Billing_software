"""Exact rupee amounts and half-up rounding (D15, BR-03, BR-04).

All inputs and results are in rupees. Call these helpers only at the
rounding points defined by the service's business rules.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from pharmacy.common.errors import InvalidInput

RupeeInput = str | int | Decimal
_TWO_DECIMALS = Decimal("0.01")


def _decimal(value: RupeeInput) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise InvalidInput("Enter an exact number as text, an integer, or a Decimal.")
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise InvalidInput("Enter a valid number.") from error
    if not number.is_finite():
        raise InvalidInput("Enter a finite number.")
    return number


def round_rupees(value: RupeeInput) -> Decimal:
    """Round rupees to two decimals, with ties rounded away from zero."""
    number = _decimal(value)
    with localcontext() as context:
        context.prec = max(28, len(number.as_tuple().digits), number.adjusted() + 3)
        rounded = number.quantize(_TWO_DECIMALS, rounding=ROUND_HALF_UP)
    return Decimal("0.00") if rounded.is_zero() else rounded


def round_to_whole_rupee(value: RupeeInput) -> Decimal:
    """Round to a whole rupee, with 50 paise going up (BR-04).

    The result keeps two decimals: 10.50 becomes Decimal("11.00").
    """
    number = _decimal(value)
    with localcontext() as context:
        context.prec = max(28, len(number.as_tuple().digits), number.adjusted() + 3)
        whole = number.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return round_rupees(whole)


def to_rupees(value: RupeeInput) -> Decimal:
    """Convert text, integer rupees, or Decimal to rupees rounded to two decimals."""
    return round_rupees(value)


def percentage(amount: RupeeInput, rate: RupeeInput) -> Decimal:
    """Return amount * rate / 100 in rupees, rounded once to two decimals.

    A rate of "2.5" means 2.5%. Inputs retain their precision until the final
    rounding; the result is the discount or tax amount, not the remaining balance.
    """
    amount_decimal = _decimal(amount)
    rate_decimal = _decimal(rate)
    with localcontext() as context:
        context.prec = max(
            28,
            len(amount_decimal.as_tuple().digits)
            + len(rate_decimal.as_tuple().digits)
            + 2,
        )
        result = (amount_decimal * rate_decimal).scaleb(-2)
    return round_rupees(result)
