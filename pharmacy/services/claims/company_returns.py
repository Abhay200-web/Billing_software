"""Expiry returns to a company (WP10-B2, FR-CLM-02; rules in HANDOFF B26).

A return takes stock out and keeps value and GST rates on each line. It does
not change supplier dues and makes no debit note. A cancelled return keeps its
record and number, and puts the stock back. To change a return, cancel it and
enter it again.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import (
    CompanyReturn,
    CompanyReturnLine,
    ExpiryClaimLine,
)
from pharmacy.db.models.masters import Company
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase.calculator import money
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post

MAX_QUANTITY = 2**31 - 1
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class ReturnItem:
    batch_id: int
    quantity: int
    free_quantity: int = 0
    rate: Decimal | None = None
    claim_line_id: int | None = None


@dataclass(frozen=True)
class ReturnRequest:
    return_date: dt.date
    company_id: int
    items: Sequence[ReturnItem]


@dataclass(frozen=True)
class ReturnPreview:
    line_totals: tuple[Decimal, ...]
    total: Decimal


def preview_return(
    session: Session, request: ReturnRequest, *, today: dt.date | None = None
) -> ReturnPreview:
    """Check the return and show its value; writes nothing."""
    company = get_or_not_found(session, Company, request.company_id, "company")
    lines = _prepare(session, company, request, today)
    return ReturnPreview(tuple(line.total for line in lines), _total(lines))


def save_return(
    session: Session,
    user: User,
    request: ReturnRequest,
    *,
    today: dt.date | None = None,
) -> CompanyReturn:
    with unit_of_work(
        session, on_conflict="Another return was saved. Retry this return."
    ):
        company = get_or_not_found(session, Company, request.company_id, "company")
        lines = _prepare(session, company, request, today)
        saved = CompanyReturn(
            financial_year=financial_year(request.return_date),
            number=next_number(
                session, CounterName.COMPANY_RETURN, request.return_date
            ),
            return_date=request.return_date,
            company_id=company.id,
            company_name=company.name,
            total=_total(lines),
            lines=lines,
        )
        session.add(saved)
        session.flush()
        post(
            session,
            [
                Movement(
                    session.get(Batch, line.batch_id, populate_existing=True),
                    -(line.quantity + line.free_quantity),
                )
                for line in lines
            ],
            # ASSUMPTION B26: a new stock reason keeps these apart from supplier returns.
            Reason.COMPANY_RETURN,
            _reference(saved),
            saved.return_date,
        )
        _log(session, user, "Save company return", saved)
    return saved


def cancel_return(session: Session, user: User, return_id: int) -> CompanyReturn:
    with unit_of_work(session, on_conflict="The return changed. Open it again."):
        session.execute(
            update(CompanyReturn)
            .where(CompanyReturn.id == return_id)
            .values(is_cancelled=CompanyReturn.is_cancelled)
            .execution_options(synchronize_session=False)
        )
        saved = return_for_id(session, return_id)
        if saved.is_cancelled:
            raise NotAllowed("This company return is already cancelled.")
        post(
            session,
            [
                Movement(
                    session.get(Batch, line.batch_id, populate_existing=True),
                    line.quantity + line.free_quantity,
                )
                for line in saved.lines
            ],
            Reason.COMPANY_RETURN,
            _reference(saved),
            saved.return_date,
        )
        saved.is_cancelled = True
        _log(session, user, "Cancel company return", saved)
    return saved


def return_for_id(session: Session, return_id: int) -> CompanyReturn:
    saved = session.scalar(
        select(CompanyReturn)
        .where(CompanyReturn.id == return_id)
        .options(selectinload(CompanyReturn.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("The company return was not found.")
    return saved


def search_returns(
    session: Session,
    *,
    company_id: int | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
    include_cancelled: bool = False,
) -> list[CompanyReturn]:
    for day in (start, end):
        if day is not None:
            financial_year(day)
    if start is not None and end is not None and start > end:
        raise InvalidInput("The start date must be on or before the end date.")
    query = select(CompanyReturn)
    if company_id is not None:
        query = query.where(CompanyReturn.company_id == company_id)
    if start is not None:
        query = query.where(CompanyReturn.return_date >= start)
    if end is not None:
        query = query.where(CompanyReturn.return_date <= end)
    if not include_cancelled:
        query = query.where(CompanyReturn.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(CompanyReturn.return_date, CompanyReturn.id)
            .options(selectinload(CompanyReturn.lines))
            .execution_options(populate_existing=True)
        )
    )


def claim_has_active_return(session: Session, claim_line_ids: Sequence[int]) -> bool:
    """True while a company return that is not cancelled uses one of these claim lines."""
    if not claim_line_ids:
        return False
    return (
        session.scalar(
            select(CompanyReturnLine.id)
            .join(CompanyReturn, CompanyReturnLine.return_id == CompanyReturn.id)
            .where(
                CompanyReturnLine.claim_line_id.in_(list(claim_line_ids)),
                CompanyReturn.is_cancelled.is_(False),
            )
            .limit(1)
        )
        is not None
    )


def _total(lines: Sequence[CompanyReturnLine]) -> Decimal:
    return money(sum((line.total for line in lines), ZERO), "return total")


def _whole(value: object, label: str, *, minimum: int) -> int:
    if type(value) is not int or not minimum <= value <= MAX_QUANTITY:
        raise InvalidInput(
            f"Enter a whole {label} of {minimum} or more within the supported range."
        )
    return value


def _prepare(
    session: Session,
    company: Company,
    request: ReturnRequest,
    today: dt.date | None,
) -> list[CompanyReturnLine]:
    today = dt.date.today() if today is None else today
    financial_year(request.return_date)
    if request.return_date > today:
        raise InvalidInput("The return date cannot be after today.")
    if not request.items:
        raise InvalidInput("Add at least one batch to return.")
    lines: list[CompanyReturnLine] = []
    needed: dict[int, int] = defaultdict(int)
    batches: dict[int, Batch] = {}
    for number, item in enumerate(request.items, 1):
        # ASSUMPTION B26: paid quantity above 0, free quantity separate; any batch
        # with stock, expired or locked.
        quantity = _whole(item.quantity, "quantity", minimum=1)
        free = _whole(item.free_quantity, "free quantity", minimum=0)
        batch = get_or_not_found(session, Batch, item.batch_id, "batch")
        session.refresh(batch)
        session.refresh(batch.product)
        if batch.product.company_id != company.id:
            raise InvalidInput("Choose a batch belonging to the return company.")
        if request.return_date < batch.entry_date:
            raise InvalidInput("The return date cannot be before the batch entry date.")
        claim_line = _claim_line(session, item, company)
        # ASSUMPTION B26: the user may change the batch's saved purchase rate.
        rate = money(
            batch.purchase_rate if item.rate is None else item.rate, "return rate"
        )
        tax = batch.product.tax
        lines.append(
            CompanyReturnLine(
                line_no=number,
                claim_line_id=None if claim_line is None else claim_line.id,
                claim_reference=""
                if claim_line is None
                else f"{claim_line.claim.financial_year}/{claim_line.claim.number}",
                product_id=batch.product_id,
                batch_id=batch.id,
                product_name=batch.product.name,
                packing=batch.product.packing,
                batch_no=batch.batch_no,
                expiry_date=batch.expiry_date,
                mrp=batch.mrp,
                rate=rate,
                quantity=quantity,
                free_quantity=free,
                cgst_percent=tax.cgst_rate,
                sgst_percent=tax.sgst_rate,
                igst_percent=tax.igst_rate,
                total=money(rate * quantity, "return line amount"),
            )
        )
        needed[batch.id] += quantity + free
        batches[batch.id] = batch
    for batch_id, quantity in needed.items():
        batch = batches[batch_id]
        if quantity > batch.stock:
            raise InvalidInput(
                f"Only {batch.stock} left in batch {batch.batch_no} of "
                f"{batch.product.name}, but {quantity} are being returned."
            )
    return lines


def _claim_line(
    session: Session, item: ReturnItem, company: Company
) -> ExpiryClaimLine | None:
    if item.claim_line_id is None:
        return None
    # ASSUMPTION B26: the link is optional; a claim line may be returned in parts.
    line = session.get(ExpiryClaimLine, item.claim_line_id)
    if line is None or line.batch_id != item.batch_id:
        raise InvalidInput("That claim line does not belong to this batch.")
    claim = line.claim
    if claim.is_cancelled:
        raise NotAllowed("That expiry claim is cancelled.")
    if claim.company_id != company.id:
        raise InvalidInput("That claim line belongs to another company.")
    return line


def _reference(saved: CompanyReturn) -> str:
    return f"{saved.financial_year}/{saved.number}"


def _log(session: Session, user: User, action: str, saved: CompanyReturn) -> None:
    activity.log(
        session,
        user,
        "company_return",
        action,
        f"{_reference(saved)}, Rs {saved.total}",
    )


@dataclass(frozen=True)
class ReturnPrintLine:
    number: int
    product_code: str
    product_name: str
    packing: str
    batch_no: str
    expiry_date: dt.date | None
    mrp: Decimal
    rate: Decimal
    quantity: int
    free_quantity: int
    cgst_percent: Decimal
    sgst_percent: Decimal
    igst_percent: Decimal
    total: Decimal
    claim_reference: str


@dataclass(frozen=True)
class ReturnPrintData:
    number: int
    financial_year: int
    return_date: dt.date
    company_name: str
    is_cancelled: bool
    total: Decimal
    lines: tuple[ReturnPrintLine, ...]


def return_print_data(session: Session, return_id: int) -> ReturnPrintData:
    """The reprint copy. GST rates are shown beside the value, not added to it."""
    saved = return_for_id(session, return_id)
    return ReturnPrintData(
        saved.number,
        saved.financial_year,
        saved.return_date,
        saved.company_name,
        saved.is_cancelled,
        saved.total,
        tuple(
            ReturnPrintLine(
                line.line_no,
                line.product.code,
                line.product_name,
                line.packing,
                line.batch_no,
                line.expiry_date,
                line.mrp,
                line.rate,
                line.quantity,
                line.free_quantity,
                line.cgst_percent,
                line.sgst_percent,
                line.igst_percent,
                line.total,
                line.claim_reference,
            )
            for line in saved.lines
        ),
    )
