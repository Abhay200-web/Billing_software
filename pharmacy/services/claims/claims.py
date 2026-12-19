"""Expiry-claim entry, editing, adjustment, cancellation and copy (WP10-B1).

Claims record requests. Stock removal belongs to WP10-B2. Values use the
saved purchase rate initially, without GST, as agreed in HANDOFF B25.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import ExpiryClaim, ExpiryClaimLine
from pharmacy.db.models.masters import Company
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.claims.calculator import (
    ClaimAmounts,
    ClaimLineInput,
    calculate_claim,
)
from pharmacy.services.claims.company_returns import claim_has_active_return
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.security import activity

MAX_QUANTITY = 2**31 - 1


@dataclass(frozen=True)
class ClaimItem:
    batch_id: int
    quantity: int
    rate: Decimal | None = None
    reason: str = ""
    line_id: int | None = None


@dataclass(frozen=True)
class ClaimRequest:
    claim_date: dt.date
    company_id: int
    items: Sequence[ClaimItem]


@dataclass(frozen=True)
class ClaimPreview:
    amounts: ClaimAmounts
    warnings: tuple[str, ...]


def preview_claim(session: Session, request: ClaimRequest) -> ClaimPreview:
    """Show values and stock warnings before save; warnings do not block saving."""
    financial_year(request.claim_date)
    get_or_not_found(session, Company, request.company_id, "company")
    return _prepare(session, request.company_id, request.items)[1]


def save_claim(session: Session, user: User, request: ClaimRequest) -> ExpiryClaim:
    with unit_of_work(
        session, on_conflict="Another claim was saved. Retry this claim."
    ):
        year = financial_year(request.claim_date)
        company = get_or_not_found(session, Company, request.company_id, "company")
        lines, preview = _prepare(session, company.id, request.items)
        saved = ExpiryClaim(
            financial_year=year,
            number=next_number(session, CounterName.CLAIM, request.claim_date),
            claim_date=request.claim_date,
            company_id=company.id,
            company_name=company.name,
            total=preview.amounts.total,
            lines=lines,
        )
        session.add(saved)
        _log(session, user, "Save expiry claim", saved)
    return saved


def request_for_claim(session: Session, claim_id: int) -> ClaimRequest:
    """Reconstruct editing inputs from historical lines, retaining their IDs/rates."""
    saved = claim_for_id(session, claim_id)
    return ClaimRequest(
        saved.claim_date,
        saved.company_id,
        tuple(
            ClaimItem(line.batch_id, line.quantity, line.rate, line.reason, line.id)
            for line in saved.lines
        ),
    )


def preview_edit(
    session: Session, claim_id: int, items: Sequence[ClaimItem]
) -> ClaimPreview:
    saved = claim_for_id(session, claim_id)
    _changeable(session, saved)
    return _prepare(session, saved.company_id, items, saved)[1]


def edit_claim(
    session: Session, user: User, claim_id: int, items: Sequence[ClaimItem]
) -> ExpiryClaim:
    """Edit quantities, prices and lines while retaining the issued header/number."""
    with unit_of_work(session, on_conflict="The claim changed. Reopen it and retry."):
        saved = _locked_claim(session, claim_id)
        _changeable(session, saved)
        lines, preview = _prepare(session, saved.company_id, items, saved)
        saved.lines.clear()
        session.flush()
        saved.lines.extend(lines)
        saved.total = preview.amounts.total
        _log(session, user, "Edit expiry claim", saved)
    return saved


def set_adjusted(
    session: Session, user: User, claim_id: int, changes: Mapping[int, bool]
) -> ExpiryClaim:
    """Mark/unmark whole lines together, retaining quantities and prices (B25)."""
    with unit_of_work(session, on_conflict="The claim changed. Open it again."):
        saved = _locked_claim(session, claim_id)
        _active(saved)
        if not changes:
            raise InvalidInput("Choose at least one claim line to adjust.")
        lines = {line.id: line for line in saved.lines}
        for line_id, adjusted in changes.items():
            if line_id not in lines:
                raise InvalidInput("That line does not belong to this claim.")
            if type(adjusted) is not bool:
                raise InvalidInput("Choose adjusted or not adjusted for each line.")
            # ASSUMPTION B25: adjustment marks whole lines; shop confirmation pending.
            lines[line_id].is_adjusted = adjusted
        _log(session, user, "Adjust expiry claim", saved)
    return saved


def cancel_claim(session: Session, user: User, claim_id: int) -> ExpiryClaim:
    with unit_of_work(session, on_conflict="The claim changed. Open it again."):
        saved = _locked_claim(session, claim_id)
        _changeable(session, saved)
        saved.is_cancelled = True
        _log(session, user, "Cancel expiry claim", saved)
    return saved


def claim_for_id(session: Session, claim_id: int) -> ExpiryClaim:
    saved = session.scalar(
        select(ExpiryClaim)
        .where(ExpiryClaim.id == claim_id)
        .options(selectinload(ExpiryClaim.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("The expiry claim was not found.")
    return saved


def search_claims(
    session: Session,
    *,
    company_id: int | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
    include_cancelled: bool = False,
) -> list[ExpiryClaim]:
    for day in (start, end):
        if day is not None:
            financial_year(day)
    if start is not None and end is not None and start > end:
        raise InvalidInput("The start date must be on or before the end date.")
    query = select(ExpiryClaim)
    if company_id is not None:
        query = query.where(ExpiryClaim.company_id == company_id)
    if start is not None:
        query = query.where(ExpiryClaim.claim_date >= start)
    if end is not None:
        query = query.where(ExpiryClaim.claim_date <= end)
    if not include_cancelled:
        query = query.where(ExpiryClaim.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(ExpiryClaim.claim_date, ExpiryClaim.id)
            .options(selectinload(ExpiryClaim.lines))
            .execution_options(populate_existing=True)
        )
    )


def _locked_claim(session: Session, claim_id: int) -> ExpiryClaim:
    session.execute(
        update(ExpiryClaim)
        .where(ExpiryClaim.id == claim_id)
        .values(is_cancelled=ExpiryClaim.is_cancelled)
        .execution_options(synchronize_session=False)
    )
    return claim_for_id(session, claim_id)


def _active(saved: ExpiryClaim) -> None:
    if saved.is_cancelled:
        raise NotAllowed("This expiry claim is cancelled.")


def _changeable(session: Session, saved: ExpiryClaim) -> None:
    _active(saved)
    # ASSUMPTION B25: adjusted lines block edit/cancel until unmarked.
    if any(line.is_adjusted for line in saved.lines):
        raise NotAllowed("This claim has adjusted lines. Unmark them first.")
    # ASSUMPTION B26: an active company return that uses a claim line blocks edit/cancel.
    if claim_has_active_return(session, [line.id for line in saved.lines]):
        raise NotAllowed("A company return uses this claim. Cancel the return first.")


def _prepare(
    session: Session,
    company_id: int,
    items: Sequence[ClaimItem],
    previous: ExpiryClaim | None = None,
) -> tuple[list[ExpiryClaimLine], ClaimPreview]:
    if not items:
        raise InvalidInput("Add at least one batch to the claim.")
    sources = {} if previous is None else {line.id: line for line in previous.lines}
    seen = set()
    lines = []
    quantities: dict[int, int] = defaultdict(int)
    batches = {}
    for number, item in enumerate(items, 1):
        # ASSUMPTION B25: positive whole quantities; no expiry eligibility check.
        if type(item.quantity) is not int or not 0 < item.quantity <= MAX_QUANTITY:
            raise InvalidInput(
                "Enter a whole claim quantity greater than 0 within the supported range."
            )
        batch = get_or_not_found(session, Batch, item.batch_id, "batch")
        session.refresh(batch)
        session.refresh(batch.product)
        if previous is None and item.rate is not None:
            raise InvalidInput(
                "New claims use the batch purchase rate. Edit the saved claim to change it."
            )
        source = None
        if item.line_id is not None:
            source = sources.get(item.line_id)
            if source is None or source.batch_id != item.batch_id:
                raise InvalidInput(
                    "That original line does not belong to this claim and batch."
                )
            if source.id in seen:
                raise InvalidInput("Choose each original claim line only once.")
            seen.add(source.id)
        if source is None and batch.product.company_id != company_id:
            raise InvalidInput("Choose a batch belonging to the claim company.")
        rate = (
            item.rate
            if item.rate is not None
            else (batch.purchase_rate if source is None else source.rate)
        )
        line = ExpiryClaimLine(
            line_no=number,
            product_id=batch.product_id,
            batch_id=batch.id,
            product_name=batch.product.name if source is None else source.product_name,
            packing=batch.product.packing if source is None else source.packing,
            batch_no=batch.batch_no if source is None else source.batch_no,
            expiry_date=batch.expiry_date if source is None else source.expiry_date,
            mrp=batch.mrp if source is None else source.mrp,
            rate=rate,
            quantity=item.quantity,
            reason=clean_text(item.reason, "claim reason", 50),
            is_adjusted=False,
        )
        lines.append(line)
        quantities[batch.id] += item.quantity
        batches[batch.id] = batch
    amounts = calculate_claim(
        ClaimLineInput(line.quantity, line.rate) for line in lines
    )
    for line, total in zip(lines, amounts.line_totals, strict=True):
        line.total = total
    # ASSUMPTION B25: stock excess is a warning, and other claims do not count.
    warnings = tuple(
        f"Claim quantity {quantity} exceeds stock {batches[key].stock} in batch {batches[key].batch_no}."
        for key, quantity in quantities.items()
        if quantity > batches[key].stock
    )
    return lines, ClaimPreview(amounts, warnings)


def _log(session: Session, user: User, action: str, saved: ExpiryClaim) -> None:
    activity.log(
        session,
        user,
        "expiry_claim",
        action,
        f"Claim {saved.financial_year}/{saved.number}, Rs {saved.total}",
    )


@dataclass(frozen=True)
class ClaimPrintLine:
    number: int
    product_code: str
    product_name: str
    packing: str
    batch_no: str
    expiry_date: dt.date | None
    mrp: Decimal
    quantity: int
    rate: Decimal
    total: Decimal
    reason: str
    is_adjusted: bool


@dataclass(frozen=True)
class ClaimPrintData:
    number: int
    financial_year: int
    claim_date: dt.date
    company_name: str
    is_cancelled: bool
    total: Decimal
    lines: tuple[ClaimPrintLine, ...]


def claim_print_data(session: Session, claim_id: int) -> ClaimPrintData:
    """Read the saved copy, using current product codes so transfers are followed."""
    saved = claim_for_id(session, claim_id)
    return ClaimPrintData(
        saved.number,
        saved.financial_year,
        saved.claim_date,
        saved.company_name,
        saved.is_cancelled,
        saved.total,
        tuple(
            ClaimPrintLine(
                line.line_no,
                line.product.code,
                line.product_name,
                line.packing,
                line.batch_no,
                line.expiry_date,
                line.mrp,
                line.quantity,
                line.rate,
                line.total,
                line.reason,
                line.is_adjusted,
            )
            for line in saved.lines
        ),
    )
