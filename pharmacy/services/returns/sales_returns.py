"""Record sales-return value and stock together (WP08-B1, FR-RET-01).

Valuation follows the agreed calculator. Settlement and cash refunds are
separate work, as recorded in HANDOFF WP08-B1.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.sales import SalesReturn, SalesReturnLine
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.returns.sales_calculator import (
    ReturnAmounts,
    ReturnHistory,
    ReturnQuantity,
    SoldLine,
    calculate_return,
)
from pharmacy.services.security import activity
from pharmacy.services.stock.posting import Movement, Reason, post


@dataclass(frozen=True)
class ReturnRequest:
    bill_id: int
    return_date: dt.date
    items: Sequence[ReturnQuantity]


def preview_return(
    session: Session, request: ReturnRequest, *, today: dt.date | None = None
) -> ReturnAmounts:
    """Read the original snapshots and remaining quantities without saving."""
    return _prepare(session, request, today=today)[1]


def save_return(
    session: Session,
    user: User,
    request: ReturnRequest,
    *,
    today: dt.date | None = None,
) -> SalesReturn:
    """Commit the numbered return, stock movements and activity log together."""
    with unit_of_work(
        session, on_conflict="The bill changed. Reopen it and retry the sales return."
    ):
        _lock_bill(session, request.bill_id)
        bill, amounts = _prepare(session, request, today=today)
        saved = SalesReturn(
            number=next_number(session, CounterName.RETURN, request.return_date),
            financial_year=financial_year(request.return_date),
            return_date=request.return_date,
            bill_id=bill.id,
            bill_number=bill.number,
            bill_financial_year=bill.financial_year,
            bill_date=bill.bill_date,
            customer_id=bill.customer_id,
            customer_name=bill.customer_name,
            is_cash=bill.is_cash,
            full_bill=amounts.full_bill,
            product_value=amounts.product_value,
            cgst=amounts.cgst,
            sgst=amounts.sgst,
            net=amounts.net,
        )
        sources = {line.id: line for line in bill.lines}
        snapshots = (
            "product_id",
            "batch_id",
            "batch_no",
            "expiry_date",
            "mrp",
            "rate",
            "hsn_code",
            "cgst_percent",
            "sgst_percent",
        )
        movements = []
        for number, value in enumerate(amounts.lines, 1):
            source = sources[value.bill_line_id]
            saved.lines.append(
                SalesReturnLine(
                    bill_line_id=source.id,
                    line_no=number,
                    **{name: getattr(source, name) for name in snapshots},
                    quantity=value.quantity,
                    free_quantity=value.free_quantity,
                    product_value=value.product_value,
                    cgst=value.cgst,
                    sgst=value.sgst,
                    total=value.total,
                )
            )
            movements.append(
                Movement(
                    session.get(Batch, source.batch_id, populate_existing=True),
                    value.quantity + value.free_quantity,
                )
            )
        session.add(saved)
        post(
            session,
            movements,
            Reason.SALES_RETURN,
            _reference(saved),
            saved.return_date,
        )
        activity.log(
            session, user, "sales_return", "Save sales return", _reference(saved)
        )
    return saved


def cancel_return(session: Session, user: User, return_id: int) -> SalesReturn:
    """Reverse the saved stock movements and retain the return and its number."""
    with unit_of_work(
        session, on_conflict="The return changed. Open it again and retry."
    ):
        saved = return_for_id(session, return_id)
        _lock_bill(session, saved.bill_id)
        saved = return_for_id(session, return_id)
        if saved.is_cancelled:
            raise NotAllowed("This sales return is already cancelled.")
        movements = [
            Movement(
                session.get(Batch, line.batch_id, populate_existing=True),
                -(line.quantity + line.free_quantity),
            )
            for line in saved.lines
        ]
        post(
            session,
            movements,
            Reason.SALES_RETURN,
            _reference(saved),
            saved.return_date,
        )
        saved.is_cancelled = True
        activity.log(
            session, user, "sales_return", "Cancel sales return", _reference(saved)
        )
    return saved


def return_for_id(session: Session, return_id: int) -> SalesReturn:
    saved = session.scalar(
        select(SalesReturn)
        .where(SalesReturn.id == return_id)
        .options(selectinload(SalesReturn.lines))
        .execution_options(populate_existing=True)
    )
    if saved is None:
        raise NotFound("The sales return was not found.")
    return saved


def search_returns(
    session: Session,
    *,
    bill_id: int | None = None,
    customer_id: int | None = None,
    include_cancelled: bool = False,
) -> list[SalesReturn]:
    query = select(SalesReturn)
    if bill_id is not None:
        query = query.where(SalesReturn.bill_id == bill_id)
    if customer_id is not None:
        query = query.where(SalesReturn.customer_id == customer_id)
    if not include_cancelled:
        query = query.where(SalesReturn.is_cancelled.is_(False))
    return list(
        session.scalars(
            query.order_by(SalesReturn.return_date, SalesReturn.id)
            .options(selectinload(SalesReturn.lines))
            .execution_options(populate_existing=True)
        )
    )


def _lock_bill(session: Session, bill_id: int) -> None:
    # Same parent-row lock as bill edit/cancel, before checking return history.
    session.execute(
        update(Bill)
        .where(Bill.id == bill_id)
        .values(is_cancelled=Bill.is_cancelled)
        .execution_options(synchronize_session=False)
    )


def _prepare(
    session: Session, request: ReturnRequest, *, today: dt.date | None = None
) -> tuple[Bill, ReturnAmounts]:
    financial_year(request.return_date)
    today = dt.date.today() if today is None else today
    financial_year(today)
    bill = session.scalar(
        select(Bill)
        .where(Bill.id == request.bill_id)
        .options(selectinload(Bill.lines))
        .execution_options(populate_existing=True)
    )
    if bill is None:
        raise NotFound("The original bill was not found.")
    if bill.is_cancelled:
        raise NotAllowed("This bill is cancelled.")
    if request.return_date < bill.bill_date:
        raise InvalidInput("The return date cannot be before the original bill date.")
    if request.return_date > today:
        raise InvalidInput("The return date cannot be after today.")
    earlier = session.scalars(
        select(SalesReturnLine)
        .join(SalesReturn, SalesReturnLine.return_id == SalesReturn.id)
        .where(SalesReturn.bill_id == bill.id, SalesReturn.is_cancelled.is_(False))
        .execution_options(populate_existing=True)
    )
    amounts = calculate_return(
        [
            SoldLine(
                line.id,
                line.quantity,
                line.free_quantity,
                line.taxable,
                line.cgst,
                line.sgst,
            )
            for line in bill.lines
        ],
        request.items,
        bill_discount=bill.bill_discount,
        rounding=bill.rounding,
        previous=[
            ReturnHistory(
                line.bill_line_id, line.quantity, line.free_quantity, line.product_value
            )
            for line in earlier
        ],
    )
    return bill, amounts


def _reference(saved: SalesReturn) -> str:
    return f"{saved.financial_year}/{saved.number}"
