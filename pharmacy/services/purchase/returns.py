"""Purchase returns and their reversals (WP06-B3, FR-PUR-04; HANDOFF B16)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.purchase import (
    Purchase,
    PurchaseReturn,
    PurchaseReturnLine,
)
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase.calculator import LineAmounts, money
from pharmacy.services.purchase.return_calculator import (
    EMPTY,
    ReturnLineAmounts,
    calculate_return_line,
)
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post

ZERO = Decimal("0.00")
AMOUNTS = ("gross", "discount", "taxable", "cgst", "sgst", "igst")


@dataclass(frozen=True)
class ReturnItem:
    purchase_line_id: int
    quantity: int
    free_quantity: int = 0


@dataclass(frozen=True)
class ReturnRequest:
    purchase_id: int
    return_date: dt.date
    items: Sequence[ReturnItem]


@dataclass(frozen=True)
class ReturnAmounts:
    """Product-only net; GST components are retained separately for reference."""

    lines: tuple[ReturnLineAmounts, ...]
    gross: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    net: Decimal


def preview_return(
    session: Session, request: ReturnRequest, *, today: dt.date | None = None
) -> ReturnAmounts:
    """Validate quantities, saved amounts and stock; writes nothing."""
    return _prepare(session, request, today=today)[2]


def save_return(
    session: Session,
    user: User,
    request: ReturnRequest,
    *,
    today: dt.date | None = None,
) -> PurchaseReturn:
    with unit_of_work(
        session, on_conflict="The purchase changed. Open it again and retry the return."
    ):
        _lock_purchase(session, request.purchase_id)
        purchase, prepared, amounts = _prepare(session, request, today=today)
        saved = PurchaseReturn(
            number=next_number(
                session, CounterName.PURCHASE_RETURN, request.return_date
            ),
            financial_year=financial_year(request.return_date),
            return_date=request.return_date,
            purchase_id=purchase.id,
            supplier_id=purchase.supplier_id,
            supplier_name=purchase.supplier_name,
            supplier_gstin=purchase.supplier_gstin,
            invoice_number=purchase.invoice_number,
            invoice_date=purchase.invoice_date,
            tax_mode=purchase.tax_mode,
            **{name: getattr(amounts, name) for name in (*AMOUNTS, "net")},
        )
        session.add(saved)
        movements = []
        snapshot_fields = (
            "product_id",
            "batch_id",
            "batch_no",
            "expiry_date",
            "mrp",
            "purchase_rate",
            "sales_rate",
            "ptr",
            "tax_code",
            "cgst_percent",
            "sgst_percent",
            "igst_percent",
        )
        for line_no, ((item, source, batch), values) in enumerate(
            zip(prepared, amounts.lines, strict=True), start=1
        ):
            saved.lines.append(
                PurchaseReturnLine(
                    line_no=line_no,
                    purchase_line_id=source.id,
                    quantity=item.quantity,
                    free_quantity=item.free_quantity,
                    **{name: getattr(source, name) for name in snapshot_fields},
                    **{name: getattr(values, name) for name in AMOUNTS},
                    total=values.total,
                )
            )
            movements.append(Movement(batch, -(item.quantity + item.free_quantity)))
        post(
            session,
            movements,
            Reason.PURCHASE_RETURN,
            _reference(saved),
            request.return_date,
        )
        activity.log(
            session, user, "purchase_return", "Save purchase return", _reference(saved)
        )
    return saved


def cancel_return(session: Session, user: User, return_id: int) -> PurchaseReturn:
    with unit_of_work(
        session, on_conflict="The return changed. Open it again and retry."
    ):
        saved = return_for_id(session, return_id)
        _lock_purchase(session, saved.purchase_id)
        session.refresh(saved)
        if saved.is_cancelled:
            raise NotAllowed("This purchase return is already cancelled.")
        movements = [
            Movement(
                session.get(Batch, line.batch_id, populate_existing=True),
                line.quantity + line.free_quantity,
            )
            for line in saved.lines
        ]
        post(
            session,
            movements,
            Reason.PURCHASE_RETURN,
            _reference(saved),
            saved.return_date,
        )
        saved.is_cancelled = True
        activity.log(
            session,
            user,
            "purchase_return",
            "Cancel purchase return",
            _reference(saved),
        )
    return saved


def return_for_id(session: Session, return_id: int) -> PurchaseReturn:
    saved = session.scalar(
        select(PurchaseReturn)
        .where(PurchaseReturn.id == return_id)
        .options(selectinload(PurchaseReturn.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("That purchase return was not found.")
    return saved


def search_returns(
    session: Session,
    *,
    supplier_id: int | None = None,
    purchase_id: int | None = None,
    include_cancelled: bool = False,
) -> list[PurchaseReturn]:
    query = select(PurchaseReturn)
    if supplier_id is not None:
        query = query.where(PurchaseReturn.supplier_id == supplier_id)
    if purchase_id is not None:
        query = query.where(PurchaseReturn.purchase_id == purchase_id)
    if not include_cancelled:
        query = query.where(PurchaseReturn.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(
                PurchaseReturn.return_date, PurchaseReturn.id
            ).execution_options(populate_existing=True)
        )
    )


def _lock_purchase(session: Session, purchase_id: int) -> None:
    # Same parent-row lock as purchase edit/cancel: serialize remaining-quantity
    # checks and cancellations with other returns, including on a server DB.
    session.execute(
        update(Purchase)
        .where(Purchase.id == purchase_id)
        .values(is_cancelled=Purchase.is_cancelled)
        .execution_options(synchronize_session=False)
    )


def _prepare(session: Session, request: ReturnRequest, *, today: dt.date | None = None):
    today = dt.date.today() if today is None else today
    financial_year(request.return_date)
    purchase = session.scalar(
        select(Purchase)
        .where(Purchase.id == request.purchase_id)
        .options(selectinload(Purchase.lines))
        .execution_options(populate_existing=True)
    )
    if purchase is None:
        raise NotFound("The original purchase was not found.")
    if purchase.is_cancelled:
        raise NotAllowed("This purchase is cancelled.")
    if request.return_date < purchase.entry_date:
        raise InvalidInput("The return date cannot be before the purchase entry date.")
    if request.return_date > today:
        raise InvalidInput("The return date cannot be after today.")
    if not request.items:
        raise InvalidInput("Add at least one purchase item to return.")
    sources = {line.id: line for line in purchase.lines}
    # Sum Decimal amounts in Python; SQL sums would lose precision on SQLite.
    prior = list(
        session.scalars(
            select(PurchaseReturnLine)
            .join(PurchaseReturn, PurchaseReturnLine.return_id == PurchaseReturn.id)
            .where(
                PurchaseReturn.purchase_id == purchase.id,
                PurchaseReturn.is_cancelled.is_(False),
            )
            .execution_options(populate_existing=True)
        )
    )
    prepared, values, seen = [], [], set()
    stock_needed = {}
    for item in request.items:
        source = sources.get(item.purchase_line_id)
        if source is None:
            raise InvalidInput("That item does not belong to the selected purchase.")
        if source.id in seen:
            raise InvalidInput("The same purchase item is included twice.")
        seen.add(source.id)
        for quantity in (item.quantity, item.free_quantity):
            if type(quantity) is not int or not 0 <= quantity <= 2**63 - 1:
                raise InvalidInput(
                    "Enter whole return quantities of 0 or more within the supported range."
                )
        total = item.quantity + item.free_quantity
        if not 0 < total <= 2**63 - 1:
            raise InvalidInput("Enter a paid or free return quantity greater than 0.")
        earlier = [line for line in prior if line.purchase_line_id == source.id]
        paid = sum(line.quantity for line in earlier)
        free = sum(line.free_quantity for line in earlier)
        if (
            item.quantity + paid > source.quantity
            or item.free_quantity + free > source.free_quantity
        ):
            raise InvalidInput(
                "The return exceeds the paid or free quantity still available on the purchase."
            )
        previous = _line_amounts(earlier) if earlier else EMPTY
        original = LineAmounts(**{name: getattr(source, name) for name in AMOUNTS})
        values.append(
            calculate_return_line(
                original, source.quantity, item.quantity, paid, previous
            )
        )
        batch = session.get(Batch, source.batch_id, populate_existing=True)
        if batch is None:
            raise NotFound("The original purchase batch was not found.")
        stock_needed[batch.id] = stock_needed.get(batch.id, 0) + total
        if stock_needed[batch.id] > batch.stock:
            raise InvalidInput(
                f"Only {batch.stock} left in batch {source.batch_no}; the return needs {stock_needed[batch.id]}."
            )
        prepared.append((item, source, batch))
    totals = {
        name: money(sum((getattr(line, name) for line in values), ZERO), name)
        for name in AMOUNTS
    }
    net = money(totals["taxable"], "return total")
    return purchase, prepared, ReturnAmounts(tuple(values), **totals, net=net)


def _line_amounts(lines: list[PurchaseReturnLine]) -> LineAmounts:
    return LineAmounts(
        **{name: sum((getattr(line, name) for line in lines), ZERO) for name in AMOUNTS}
    )


def _reference(saved: PurchaseReturn) -> str:
    return f"{saved.financial_year}/{saved.number}"
