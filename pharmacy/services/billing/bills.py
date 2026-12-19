"""Save, edit and cancel sales bills (WP07-B2, B3; FR-BIL-05, 13, 14; BR-05,
BR-06, BR-08, BR-09).

One change to a bill is one unit of work: its number, its lines, the stock and
the log are saved together, or nothing is. Sums come from calculator.py, batches from
allocation.py and stock changes from posting.py.

A bill with money received against it, or a cancelled bill, cannot be changed.
An active sales return also blocks bill changes until that return is cancelled.
Not built here: credit and debit notes and bank charges on a bill.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import (
    ConfirmationNeeded,
    InvalidInput,
    NotAllowed,
    NotFound,
)
from pharmacy.db.models.billing import Bill, BillEditAudit, BillEditAuditLine, BillLine
from pharmacy.db.models.masters import Customer, Product, Route, Salesman
from pharmacy.db.models.sales import SalesReturn
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services import settings
from pharmacy.services.billing.calculator import LineInput, calculate_bill
from pharmacy.services.closing.daily import require_open_day
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.masters.taxes import tax_for_code
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.receipts.release import overdue_since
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


@dataclass
class _Previous:
    """What an edited bill had before. All empty for a new bill."""

    pieces: dict[int, int] = field(default_factory=dict)  # batch id, not yet re-billed
    rates: dict[int, Decimal] = field(default_factory=dict)  # batch id
    taxes: dict[int, tuple[Decimal, Decimal, str]] = field(default_factory=dict)

    @classmethod
    def of(cls, bill: Bill) -> "_Previous":
        previous = cls()
        for line in bill.lines:
            pieces = line.quantity + line.free_quantity
            previous.pieces[line.batch_id] = (
                previous.pieces.get(line.batch_id, 0) + pieces
            )
            previous.rates.setdefault(line.batch_id, line.rate)
            previous.taxes[line.product_id] = (
                line.cgst_percent,
                line.sgst_percent,
                line.hsn_code,
            )
        return previous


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
    _check_request(request)
    # A back-dated bill must not sell a batch that has expired by now.
    expiry_day = max(request.bill_date, today or dt.date.today())

    with unit_of_work(
        session, on_conflict="Another bill was saved just now. Save this bill again."
    ):
        # Reserving the number first also stops two bills reading the same stock.
        number = next_number(session, CounterName.BILL, request.bill_date)
        require_open_day(session, request.bill_date)
        bill = Bill(number=number, financial_year=financial_year(request.bill_date))
        _fill(session, bill, request, expiry_day, confirmed, _Previous())
        session.add(bill)
        _log(session, user, "Save bill", bill)
    return bill


def dummy_bill(
    session: Session, request: BillRequest, *, today: dt.date | None = None
) -> Bill:
    """Work out a training bill and keep nothing (FR-BIL-16).

    The batches, rates, taxes and totals are those of a real bill, but no stock,
    number, money owed or log is saved. The bill returned has no id and its
    number is 0. Whatever prints it must mark it NOT A BILL.

    It undoes everything in the session, so call it with nothing waiting to be
    saved.
    """
    _check_request(request)
    expiry_day = max(request.bill_date, today or dt.date.today())
    bill = Bill(number=0, financial_year=financial_year(request.bill_date))
    try:
        _fill(session, bill, request, expiry_day, True, _Previous())
    finally:
        session.rollback()
    return bill


def edit_bill(
    session: Session,
    user: User,
    bill_id: int,
    request: BillRequest,
    *,
    confirmed: bool = False,
    today: dt.date | None = None,
) -> Bill:
    """Replace what a saved bill says. Its number stays the same.

    The old bill is copied to the audit tables first (BR-08), its stock goes
    back and the new items are taken. Warnings work as in save_bill. A batch
    already on the bill keeps its rate when the item's rate is None, and a
    product already on the bill keeps its tax rates.
    """
    _check_request(request)
    expiry_day = max(request.bill_date, today or dt.date.today())

    with unit_of_work(session):
        bill = _changeable(session, bill_id)
        if financial_year(request.bill_date) != bill.financial_year:
            raise InvalidInput("The date must stay in the bill's financial year.")
        if request.bill_date != bill.bill_date:
            require_open_day(session, request.bill_date)
        _copy_to_audit(session, user, bill)
        previous = _Previous.of(bill)
        _return_stock(session, bill)
        _fill(session, bill, request, expiry_day, confirmed, previous)
        _log(session, user, "Edit bill", bill)
    return bill


def preview_edit(
    session: Session,
    bill_id: int,
    request: BillRequest,
    *,
    today: dt.date | None = None,
) -> Bill:
    """Work out an edited bill and keep nothing, for the screen's totals.

    Unlike dummy_bill, the stock the bill already holds counts as available. It
    undoes everything in the session.
    """
    _check_request(request)
    expiry_day = max(request.bill_date, today or dt.date.today())
    try:
        bill = _changeable(session, bill_id)
        previous = _Previous.of(bill)
        _return_stock(session, bill)
        worked = Bill(number=bill.number, financial_year=bill.financial_year)
        _fill(session, worked, request, expiry_day, True, previous)
    finally:
        session.rollback()
    return worked


def cancel_bill(session: Session, user: User, bill_id: int) -> Bill:
    """Put the stock back and mark the bill cancelled (FR-BIL-14)."""
    with unit_of_work(session):
        bill = _changeable(session, bill_id)
        _return_stock(session, bill)
        bill.is_cancelled = True
        _log(session, user, "Cancel bill", bill)
    return bill


def _check_request(request: BillRequest) -> None:
    if not request.items:
        raise InvalidInput("Add at least one item to the bill.")
    if request.is_cash not in (True, False):
        raise InvalidInput("Choose cash or credit.")


def _fill(
    session: Session,
    bill: Bill,
    request: BillRequest,
    expiry_day: dt.date,
    confirmed: bool,
    previous: _Previous,
) -> None:
    """Write the header, lines and totals, and take the stock."""
    customer = _customer(session, request)
    _header(session, bill, request, customer)

    warnings: list[str] = []
    lines: list[BillLine] = []
    inputs: list[LineInput] = []
    for item in request.items:
        _add_item(
            session,
            request,
            item,
            bill.number,
            expiry_day,
            previous,
            lines,
            inputs,
            warnings,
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

    if customer is not None:  # a cash bill too, as the legacy program did
        _check_overdue(session, customer, bill, expiry_day, warnings)
    if not request.is_cash:
        _check_credit_limit(session, customer, bill, warnings)
    if warnings and not confirmed:
        raise ConfirmationNeeded(tuple(dict.fromkeys(warnings)))


def _log(session: Session, user: User, action: str, bill: Bill) -> None:
    kind = "cash" if bill.is_cash else "credit"
    activity.log(
        session,
        user,
        SCREEN_BILLING,
        action,
        f"bill {bill.number} ({kind}), {bill.customer_name}, Rs {bill.net}",
    )


def _changeable(session: Session, bill_id: int) -> Bill:
    """The bill, locked and read again, or the reason it cannot be changed."""
    # Writing first locks the database, so two PCs cannot both return the stock.
    session.execute(
        update(Bill)
        .where(Bill.id == bill_id)
        .values(is_cancelled=Bill.is_cancelled)
        .execution_options(synchronize_session=False)
    )
    bill = session.get(Bill, bill_id, populate_existing=True)
    if bill is None:
        raise NotFound("The bill was not found.")
    session.expire(bill, ["lines"])
    if bill.is_cancelled:
        raise NotAllowed("This bill is cancelled.")
    if (
        session.scalar(
            select(SalesReturn.id)
            .where(SalesReturn.bill_id == bill.id, SalesReturn.is_cancelled.is_(False))
            .limit(1)
        )
        is not None
    ):
        raise NotAllowed("This bill has active sales returns. Cancel them first.")
    # A cash bill is paid as part of the bill itself, so it can still be changed.
    if not bill.is_cash and bill.amount_received > 0:
        raise NotAllowed(
            "Money has been received against this bill, so it cannot be changed."
        )
    return bill


def _copy_to_audit(session: Session, user: User, bill: Bill) -> None:
    copy = _copy(bill, BillEditAudit, ("id", "bill_id", "changed_at", "changed_by_id"))
    copy.bill_id, copy.changed_by_id = bill.id, user.id
    copy.lines = [
        _copy(line, BillEditAuditLine, ("id", "audit_id")) for line in bill.lines
    ]
    session.add(copy)


def _copy(source: object, model: type, skip: tuple[str, ...]):
    names = [c.key for c in model.__table__.columns if c.key not in skip]
    return model(**{name: getattr(source, name) for name in names})


def _return_stock(session: Session, bill: Bill) -> None:
    """Put back what the bill took: the opposite of the sale in the history."""
    post(
        session,
        [
            Movement(
                session.get(Batch, line.batch_id), line.quantity + line.free_quantity
            )
            for line in bill.lines
        ],
        Reason.SALE,
        str(bill.number),
        bill.bill_date,
    )


def _customer(session: Session, request: BillRequest) -> Customer | None:
    if request.customer_id is None:
        if not request.is_cash:
            raise InvalidInput("Choose a customer for a credit bill.")
        return None
    return get_or_not_found(session, Customer, request.customer_id, "customer")


def _header(
    session: Session, bill: Bill, request: BillRequest, customer: Customer | None
) -> None:
    bill.bill_date = request.bill_date
    bill.is_cash = request.is_cash
    bill.supplied_by = clean_text(request.supplied_by, "supplied by", 50)
    bill.delivery_date = request.delivery_date
    if customer is None:
        bill.customer_id = None
        bill.address_line_1 = bill.address_line_2 = bill.address_line_3 = ""
        bill.phone = ""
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


def _add_item(
    session: Session,
    request: BillRequest,
    item: SaleItem,
    number: int,
    expiry_day: dt.date,
    previous: _Previous,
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
        already_sold=previous.pieces,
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
    if product.id in previous.taxes:
        cgst, sgst, hsn_code = previous.taxes[product.id]
    else:
        tax = tax_for_code(session, product.tax.code)
        cgst, sgst, hsn_code = tax.cgst, tax.sgst, product.hsn_code
    for part in chosen.slices:
        if part.batch.id in previous.pieces:
            previous.pieces[part.batch.id] -= part.quantity + part.free_quantity
        rate = item.rate
        if rate is None:
            rate = previous.rates.get(part.batch.id, part.batch.sales_rate)
        entry = LineInput(
            quantity=part.quantity,
            rate=rate,
            cgst_percent=cgst,
            sgst_percent=sgst,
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
                hsn_code=hsn_code,
                quantity=part.quantity,
                free_quantity=part.free_quantity,
                item_discount_percent=item.item_discount_percent,
                discount_percent=item.discount_percent,
                cgst_percent=cgst,
                sgst_percent=sgst,
            )
        )


def _check_overdue(
    session: Session,
    customer: Customer,
    bill: Bill,
    today: dt.date,
    warnings: list[str],
) -> None:
    """Warn about an old unpaid bill. A release skips the warning once."""
    # ASSUMPTION Q4, Q5: warn only; see SRS 11.2.
    since = overdue_since(session, customer, today, except_bill_id=bill.id)
    if since is None:
        return
    if customer.released:
        customer.released = False  # undone with the rest if nothing is saved
        return
    warnings.append(
        f"{customer.name} has a bill of {since:%d-%m-%Y} unpaid for "
        f"{(today - since).days} days (allowed: {customer.credit_days})."
    )


def _check_credit_limit(
    session: Session, customer: Customer, bill: Bill, warnings: list[str]
) -> None:
    """Warn only. A limit of 0 means that no limit was set."""
    # ASSUMPTION Q5: warn only; see SRS 11.2.
    if customer.credit_limit <= 0:
        return
    others = [
        Bill.customer_id == customer.id,
        Bill.is_settled.is_(False),
        Bill.is_cancelled.is_(False),
    ]
    if bill.id is not None:  # an edited bill is counted once, at its new amount
        others.append(Bill.id != bill.id)
    owed = sum(
        (
            bill_net - received
            for bill_net, received in session.execute(
                select(Bill.net, Bill.amount_received).where(*others)
            )
        ),
        _ZERO,
    )
    if owed + bill.net > customer.credit_limit:
        warnings.append(
            f"{customer.name} will owe Rs {owed + bill.net}, over the credit limit of "
            f"Rs {customer.credit_limit}."
        )
