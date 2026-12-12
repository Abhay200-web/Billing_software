"""Save a sales bill (WP07-B2, FR-BIL-05, BR-05, BR-06, BR-09).

One bill is one unit of work: its number, its lines, the stock and the log are
saved together, or nothing is. Sums come from calculator.py, batches from
allocation.py and stock changes from posting.py.

Not built here: credit and debit notes and bank charges on a bill, and
changing or cancelling a saved bill (WP07-B3).
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import ConfirmationNeeded, InvalidInput
from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.masters import Customer, Product, Route, Salesman
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services import settings
from pharmacy.services.billing.calculator import LineInput, calculate_bill
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.masters.taxes import tax_for_code
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.security import activity
from pharmacy.services.stock.allocation import allocate
from pharmacy.services.stock.posting import Movement, Reason, post

SCREEN_BILLING = "billing"
_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class SaleItem:
    """One product on the screen. It can become several lines, one per batch."""

    product_id: int
    quantity: int
    free_quantity: int = 0
    rate: Decimal | None = None  # None: the sales rate of each batch
    item_discount_percent: Decimal = Decimal(0)
    discount_percent: Decimal = Decimal(0)
    batch_id: int | None = None  # the batch the user picked, used first


@dataclass(frozen=True)
class BillRequest:
    bill_date: dt.date
    is_cash: bool
    items: Sequence[SaleItem]
    customer_id: int | None = None  # needed for a credit bill
    customer_name: str = ""  # typed, for a cash sale without a customer record
    bill_discount: Decimal = _ZERO  # an amount in rupees
    salesman_id: int | None = None  # None: the customer's
    route_id: int | None = None  # None: the customer's
    supplied_by: str = ""
    delivery_date: dt.date | None = None


def save_bill(
    session: Session,
    user: User,
    request: BillRequest,
    *,
    confirmed: bool = False,
    today: dt.date | None = None,
) -> Bill:
    """Save the bill, take the stock, and mark it paid or owed.

    A short expiry or a passed credit limit raises ConfirmationNeeded and saves
    nothing, not even the number. Call again with confirmed=True to save anyway.
    """
    if not request.items:
        raise InvalidInput("Add at least one item to the bill.")
    if request.is_cash not in (True, False):
        raise InvalidInput("Choose cash or credit.")
    # A back-dated bill must not sell a batch that has expired by now.
    expiry_day = max(request.bill_date, today or dt.date.today())

    with unit_of_work(
        session, on_conflict="Another bill was saved just now. Save this bill again."
    ):
        # Reserving the number first also stops two bills reading the same stock.
        number = next_number(session, CounterName.BILL, request.bill_date)
        customer = _customer(session, request)
        bill = _header(session, request, customer)
        bill.number = number
        bill.financial_year = financial_year(request.bill_date)

        warnings: list[str] = []
        lines: list[BillLine] = []
        inputs: list[LineInput] = []
        for item in request.items:
            _add_item(
                session, request, item, number, expiry_day, lines, inputs, warnings
            )

        amounts = calculate_bill(inputs, request.bill_discount)
        for line_no, (line, sums) in enumerate(zip(lines, amounts.lines), start=1):
            line.line_no = line_no
            line.item_discount = sums.item_discount
            line.discount = sums.discount
            line.taxable = sums.taxable
            line.cgst = sums.cgst
            line.sgst = sums.sgst
        bill.lines = lines
        bill.taxable = amounts.taxable
        bill.cgst = amounts.cgst
        bill.sgst = amounts.sgst
        bill.bill_discount = amounts.bill_discount
        bill.rounding = amounts.rounding
        bill.net = amounts.net
        bill.is_settled = request.is_cash  # BR-06
        bill.amount_received = amounts.net if request.is_cash else _ZERO

        if not request.is_cash:
            _check_credit_limit(session, customer, amounts.net, warnings)
        if warnings and not confirmed:
            raise ConfirmationNeeded(tuple(dict.fromkeys(warnings)))

        session.add(bill)
        kind = "cash" if request.is_cash else "credit"
        activity.log(
            session,
            user,
            SCREEN_BILLING,
            "Save bill",
            f"bill {number} ({kind}), {bill.customer_name}, Rs {bill.net}",
        )
    return bill


def _customer(session: Session, request: BillRequest) -> Customer | None:
    if request.customer_id is None:
        if not request.is_cash:
            raise InvalidInput("Choose a customer for a credit bill.")
        return None
    return get_or_not_found(session, Customer, request.customer_id, "customer")


def _header(session: Session, request: BillRequest, customer: Customer | None) -> Bill:
    bill = Bill(
        bill_date=request.bill_date,
        is_cash=request.is_cash,
        supplied_by=clean_text(request.supplied_by, "supplied by", 50),
        delivery_date=request.delivery_date,
    )
    if customer is None:
        bill.customer_name = clean_text(
            request.customer_name, "customer name", 50, required=True
        )
        bill.gstin = ""
        salesman_id, route_id = request.salesman_id, request.route_id
    else:
        bill.customer_id = customer.id
        bill.customer_name = customer.name
        bill.address_line_1 = customer.address_line_1
        bill.address_line_2 = customer.address_line_2
        bill.address_line_3 = customer.address_line_3
        bill.phone = customer.phone
        bill.gstin = customer.gstin
        salesman_id = request.salesman_id or customer.salesman_id
        route_id = request.route_id or customer.route_id
    if salesman_id is not None:
        get_or_not_found(session, Salesman, salesman_id, "salesman")
    if route_id is not None:
        get_or_not_found(session, Route, route_id, "route")
    bill.salesman_id, bill.route_id = salesman_id, route_id
    # BR-09: only marked, and only when the cess setting is on. No tax is added.
    # ASSUMPTION Q1: see SRS 11.2.
    bill.kfc_flag = (
        settings.get_bool(session, "cess_flag") and len(bill.gstin.strip()) != 15
    )
    return bill


def _add_item(
    session: Session,
    request: BillRequest,
    item: SaleItem,
    number: int,
    expiry_day: dt.date,
    lines: list[BillLine],
    inputs: list[LineInput],
    warnings: list[str],
) -> None:
    """Choose the batches, take their stock, and add one line for each."""
    product = get_or_not_found(session, Product, item.product_id, "product")
    chosen = allocate(
        session,
        product,
        item.quantity,
        expiry_day,
        free_quantity=item.free_quantity,
        first_batch_id=item.batch_id,
        warning_days=settings.get_int(session, "expiry_warning_days"),
        urgent_days=settings.get_int(session, "urgent_expiry_days"),
    )
    if chosen.urgent_expiry:
        warnings.append(f"{product.name} expires very soon.")
    elif chosen.short_expiry:
        warnings.append(f"Short expiry: {product.name}.")

    # Taken at once, so a second item of the same product sees what is left.
    post(
        session,
        [Movement(p.batch, -(p.quantity + p.free_quantity)) for p in chosen.slices],
        Reason.SALE,
        str(number),
        request.bill_date,
    )
    tax = tax_for_code(session, product.tax.code)
    for part in chosen.slices:
        rate = part.batch.sales_rate if item.rate is None else item.rate
        entry = LineInput(
            quantity=part.quantity,
            rate=rate,
            cgst_percent=tax.cgst,
            sgst_percent=tax.sgst,
            item_discount_percent=item.item_discount_percent,
            discount_percent=item.discount_percent,
        )
        inputs.append(entry)
        lines.append(
            BillLine(
                product_id=product.id,
                batch_id=part.batch.id,
                batch_no=part.batch.batch_no,
                expiry_date=part.batch.expiry_date,
                mrp=part.batch.mrp,
                rate=rate,
                hsn_code=product.hsn_code,
                quantity=part.quantity,
                free_quantity=part.free_quantity,
                item_discount_percent=item.item_discount_percent,
                discount_percent=item.discount_percent,
                cgst_percent=tax.cgst,
                sgst_percent=tax.sgst,
            )
        )


def _check_credit_limit(
    session: Session, customer: Customer, net: Decimal, warnings: list[str]
) -> None:
    """Warn only. A limit of 0 means that no limit was set."""
    # ASSUMPTION Q5: warn only; see SRS 11.2.
    if customer.credit_limit <= 0:
        return
    owed = sum(
        (
            bill_net - received
            for bill_net, received in session.execute(
                select(Bill.net, Bill.amount_received).where(
                    Bill.customer_id == customer.id, Bill.is_settled.is_(False)
                )
            )
        ),
        _ZERO,
    )
    if owed + net > customer.credit_limit:
        warnings.append(
            f"{customer.name} will owe Rs {owed + net}, over the credit limit of "
            f"Rs {customer.credit_limit}."
        )
