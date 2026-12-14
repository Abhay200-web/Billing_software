"""Quantity-only company purchase orders (WP06-B4, FR-PUR-05; HANDOFF B17)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Company, Product
from pharmacy.db.models.purchase import PurchaseOrder, PurchaseOrderLine
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.security import activity


class OrderStatus(StrEnum):
    OPEN = "OPEN"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class OrderItem:
    product_id: int
    quantity: int


@dataclass(frozen=True)
class OrderRequest:
    order_date: dt.date
    company_id: int
    items: Sequence[OrderItem]
    notes: str = ""


def save_order(session: Session, user: User, request: OrderRequest) -> PurchaseOrder:
    with unit_of_work(
        session, on_conflict="Another order was saved just now. Save this order again."
    ):
        year = financial_year(request.order_date)
        company = get_or_not_found(session, Company, request.company_id, "company")
        if not request.items:
            raise InvalidInput("Add at least one product to the order.")
        if not isinstance(request.notes, str):
            raise InvalidInput("Enter the order notes as text.")
        lines = []
        for line_no, item in enumerate(request.items, start=1):
            if type(item.quantity) is not int or not 1 <= item.quantity <= 2147483647:
                raise InvalidInput(
                    "Enter a positive whole-number quantity up to 2147483647."
                )
            product = get_or_not_found(session, Product, item.product_id, "product")
            if product.company_id != company.id:
                raise InvalidInput("Choose products belonging to the order's company.")
            lines.append(
                PurchaseOrderLine(
                    line_no=line_no,
                    product_id=product.id,
                    product_name=product.name,
                    packing=product.packing,
                    quantity=item.quantity,
                )
            )
        order = PurchaseOrder(
            financial_year=year,
            number=next_number(session, CounterName.PURCHASE_ORDER, request.order_date),
            order_date=request.order_date,
            company_id=company.id,
            company_name=company.name,
            notes=request.notes.strip(),
            status=OrderStatus.OPEN,
            lines=lines,
        )
        session.add(order)
        activity.log(
            session, user, "purchase_order", "Save purchase order", _reference(order)
        )
    return order


def order_for_id(session: Session, order_id: int) -> PurchaseOrder:
    order = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == order_id)
        .options(selectinload(PurchaseOrder.lines))
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFound("That purchase order was not found.")
    return order


def cancel_order(session: Session, user: User, order_id: int) -> PurchaseOrder:
    with unit_of_work(session, on_conflict="The order changed. Open it again."):
        order = order_for_id(session, order_id)
        changed = session.execute(
            update(PurchaseOrder)
            .where(
                PurchaseOrder.id == order_id, PurchaseOrder.status == OrderStatus.OPEN
            )
            .values(status=OrderStatus.CANCELLED)
            .execution_options(synchronize_session=False)
        )
        if changed.rowcount != 1:
            raise NotAllowed("This purchase order is already cancelled.")
        session.expire(order, ["status"])
        activity.log(
            session, user, "purchase_order", "Cancel purchase order", _reference(order)
        )
    return order


def search_orders(
    session: Session,
    *,
    company_id: int | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
    status: OrderStatus | str | None = None,
) -> list[PurchaseOrder]:
    """List all statuses unless explicitly filtered; dates are inclusive."""
    for value in (start, end):
        if value is not None:
            financial_year(value)
    if start is not None and end is not None and start > end:
        raise InvalidInput("The start date must be on or before the end date.")
    statement = select(PurchaseOrder)
    if company_id is not None:
        statement = statement.where(PurchaseOrder.company_id == company_id)
    if start is not None:
        statement = statement.where(PurchaseOrder.order_date >= start)
    if end is not None:
        statement = statement.where(PurchaseOrder.order_date <= end)
    if status is not None:
        try:
            status = OrderStatus(status)
        except (ValueError, TypeError):
            raise InvalidInput("Choose OPEN or CANCELLED order status.") from None
        statement = statement.where(PurchaseOrder.status == status)
    return list(
        session.scalars(statement.order_by(PurchaseOrder.order_date, PurchaseOrder.id))
    )


def _reference(order: PurchaseOrder) -> str:
    return f"Purchase order {order.number}, financial year {order.financial_year}"


@dataclass(frozen=True)
class OrderPrintLine:
    number: int
    product_name: str
    packing: str
    quantity: int


@dataclass(frozen=True)
class OrderPrintData:
    number: int
    financial_year: int
    order_date: dt.date
    company_name: str
    notes: str
    status: OrderStatus
    lines: tuple[OrderPrintLine, ...]


def order_print_data(session: Session, order_id: int) -> OrderPrintData:
    order = order_for_id(session, order_id)
    return OrderPrintData(
        number=order.number,
        financial_year=order.financial_year,
        order_date=order.order_date,
        company_name=order.company_name,
        notes=order.notes,
        status=OrderStatus(order.status),
        lines=tuple(
            OrderPrintLine(line.line_no, line.product_name, line.packing, line.quantity)
            for line in order.lines
        ),
    )
