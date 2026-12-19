"""Damage entries: the shop writes off its own damaged stock (WP10-B2, FR-RET-06).

Date, batch, quantity and rate only; there is no company, customer, bill,
reason or money total (HANDOFF B26). Customer returns of damaged goods are
WP08-B2. A cancelled entry keeps its record and number and puts the stock back.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import DamageEntry, DamageEntryLine
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase.calculator import money
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post

MAX_QUANTITY = 2**31 - 1


@dataclass(frozen=True)
class DamageItem:
    batch_id: int
    quantity: int
    rate: Decimal | None = None


@dataclass(frozen=True)
class DamageRequest:
    entry_date: dt.date
    items: Sequence[DamageItem]


def preview_damage(
    session: Session, request: DamageRequest, *, today: dt.date | None = None
) -> None:
    """Check the entry; writes nothing. Raises if it cannot be saved."""
    _prepare(session, request, today)


def save_damage(
    session: Session,
    user: User,
    request: DamageRequest,
    *,
    today: dt.date | None = None,
) -> DamageEntry:
    with unit_of_work(
        session, on_conflict="Another damage entry was saved. Retry this entry."
    ):
        lines = _prepare(session, request, today)
        saved = DamageEntry(
            financial_year=financial_year(request.entry_date),
            number=next_number(session, CounterName.DAMAGE, request.entry_date),
            entry_date=request.entry_date,
            lines=lines,
        )
        session.add(saved)
        session.flush()
        post(
            session,
            [
                Movement(
                    session.get(Batch, line.batch_id, populate_existing=True),
                    -line.quantity,
                )
                for line in lines
            ],
            Reason.DAMAGE,
            _reference(saved),
            saved.entry_date,
        )
        _log(session, user, "Save damage entry", saved)
    return saved


def cancel_damage(session: Session, user: User, entry_id: int) -> DamageEntry:
    with unit_of_work(session, on_conflict="The entry changed. Open it again."):
        session.execute(
            update(DamageEntry)
            .where(DamageEntry.id == entry_id)
            .values(is_cancelled=DamageEntry.is_cancelled)
            .execution_options(synchronize_session=False)
        )
        saved = damage_for_id(session, entry_id)
        if saved.is_cancelled:
            raise NotAllowed("This damage entry is already cancelled.")
        post(
            session,
            [
                Movement(
                    session.get(Batch, line.batch_id, populate_existing=True),
                    line.quantity,
                )
                for line in saved.lines
            ],
            Reason.DAMAGE,
            _reference(saved),
            saved.entry_date,
        )
        saved.is_cancelled = True
        _log(session, user, "Cancel damage entry", saved)
    return saved


def damage_for_id(session: Session, entry_id: int) -> DamageEntry:
    saved = session.scalar(
        select(DamageEntry)
        .where(DamageEntry.id == entry_id)
        .options(selectinload(DamageEntry.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("The damage entry was not found.")
    return saved


def search_damage(
    session: Session,
    *,
    start: dt.date | None = None,
    end: dt.date | None = None,
    include_cancelled: bool = False,
) -> list[DamageEntry]:
    for day in (start, end):
        if day is not None:
            financial_year(day)
    if start is not None and end is not None and start > end:
        raise InvalidInput("The start date must be on or before the end date.")
    query = select(DamageEntry)
    if start is not None:
        query = query.where(DamageEntry.entry_date >= start)
    if end is not None:
        query = query.where(DamageEntry.entry_date <= end)
    if not include_cancelled:
        query = query.where(DamageEntry.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(DamageEntry.entry_date, DamageEntry.id)
            .options(selectinload(DamageEntry.lines))
            .execution_options(populate_existing=True)
        )
    )


def _prepare(
    session: Session, request: DamageRequest, today: dt.date | None
) -> list[DamageEntryLine]:
    today = dt.date.today() if today is None else today
    financial_year(request.entry_date)
    if request.entry_date > today:
        raise InvalidInput("The entry date cannot be after today.")
    if not request.items:
        raise InvalidInput("Add at least one batch to write off.")
    lines: list[DamageEntryLine] = []
    needed: dict[int, int] = defaultdict(int)
    batches: dict[int, Batch] = {}
    for number, item in enumerate(request.items, 1):
        # ASSUMPTION B26: whole quantities above 0; locked batches are allowed.
        if type(item.quantity) is not int or not 0 < item.quantity <= MAX_QUANTITY:
            raise InvalidInput(
                "Enter a whole quantity greater than 0 within the supported range."
            )
        batch = get_or_not_found(session, Batch, item.batch_id, "batch")
        session.refresh(batch)
        session.refresh(batch.product)
        if request.entry_date < batch.entry_date:
            raise InvalidInput("The entry date cannot be before the batch entry date.")
        lines.append(
            DamageEntryLine(
                line_no=number,
                product_id=batch.product_id,
                batch_id=batch.id,
                product_name=batch.product.name,
                packing=batch.product.packing,
                batch_no=batch.batch_no,
                expiry_date=batch.expiry_date,
                mrp=batch.mrp,
                rate=money(
                    batch.purchase_rate if item.rate is None else item.rate,
                    "damage rate",
                ),
                quantity=item.quantity,
            )
        )
        needed[batch.id] += item.quantity
        batches[batch.id] = batch
    for batch_id, quantity in needed.items():
        batch = batches[batch_id]
        if quantity > batch.stock:
            raise InvalidInput(
                f"Only {batch.stock} left in batch {batch.batch_no} of "
                f"{batch.product.name}, but {quantity} are being written off."
            )
    return lines


def _reference(saved: DamageEntry) -> str:
    return f"{saved.financial_year}/{saved.number}"


def _log(session: Session, user: User, action: str, saved: DamageEntry) -> None:
    activity.log(session, user, "damage_entry", action, _reference(saved))


@dataclass(frozen=True)
class DamagePrintLine:
    number: int
    product_code: str
    product_name: str
    packing: str
    batch_no: str
    expiry_date: dt.date | None
    mrp: Decimal
    rate: Decimal
    quantity: int


@dataclass(frozen=True)
class DamagePrintData:
    number: int
    financial_year: int
    entry_date: dt.date
    is_cancelled: bool
    lines: tuple[DamagePrintLine, ...]


def damage_print_data(session: Session, entry_id: int) -> DamagePrintData:
    saved = damage_for_id(session, entry_id)
    return DamagePrintData(
        saved.number,
        saved.financial_year,
        saved.entry_date,
        saved.is_cancelled,
        tuple(
            DamagePrintLine(
                line.line_no,
                line.product.code,
                line.product_name,
                line.packing,
                line.batch_no,
                line.expiry_date,
                line.mrp,
                line.rate,
                line.quantity,
            )
            for line in saved.lines
        ),
    )
