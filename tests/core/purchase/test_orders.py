"""WP06-B4: persisted orders, cancellation, snapshots and atomic numbering."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Product
from pharmacy.db.models.purchase import PurchaseOrder, PurchaseOrderLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.numbering import CounterName, next_number
from pharmacy.services.purchase import entry, orders
from pharmacy.services.stock.transfer import transfer_product

DAY = dt.date(2026, 12, 14)


@pytest.fixture
def order_request(company, product):
    return orders.OrderRequest(
        DAY, company.id, [orders.OrderItem(product.id, 20)], " Deliver this week. "
    )


def test_save_read_and_cancel_preserve_lines_and_do_not_change_stock(
    migrated_session, migrated_engine, user, product, order_request, logged
):
    product_id = product.id
    original_prices = (
        product.mrp,
        product.purchase_rate,
        product.sales_rate,
        product.ptr,
    )
    saved = orders.save_order(migrated_session, user, order_request)
    saved_id = saved.id
    with Session(migrated_engine) as reader:
        order = orders.order_for_id(reader, saved_id)
        assert (order.number, order.financial_year, order.order_date, order.status) == (
            1,
            2026,
            DAY,
            "OPEN",
        )
        assert order.company_id == order_request.company_id
        assert order.notes == "Deliver this week."
        assert order.created_at.microsecond == 0
        assert [
            (line.line_no, line.product_id, line.quantity) for line in order.lines
        ] == [(1, product_id, 20)]
    cancelled = orders.cancel_order(migrated_session, user, saved_id)
    assert cancelled.status == "CANCELLED"
    with Session(migrated_engine) as reader:
        order = orders.order_for_id(reader, saved_id)
        assert (order.number, order.financial_year, order.status) == (
            1,
            2026,
            "CANCELLED",
        )
        assert order.lines[0].quantity == 20
        item = reader.get(Product, product_id)
        assert item.stock == 0
        assert (
            item.mrp,
            item.purchase_rate,
            item.sales_rate,
            item.ptr,
        ) == original_prices
        assert reader.scalars(select(Batch)).all() == []
        assert reader.scalars(select(StockMovement)).all() == []
    actions = [row[2] for row in logged() if row[1] == "purchase_order"]
    assert actions == ["Save purchase order", "Cancel purchase order"]


@pytest.mark.parametrize(
    "quantity", [0, -1, True, False, "2", 1.5, Decimal(2), None, 2147483648]
)
def test_invalid_quantities_leave_no_order_or_counter(
    migrated_session, user, order_request, quantity
):
    request = replace(
        order_request, items=[replace(order_request.items[0], quantity=quantity)]
    )
    with pytest.raises(InvalidInput, match="whole-number"):
        orders.save_order(migrated_session, user, request)
    assert migrated_session.scalars(select(PurchaseOrder)).all() == []
    assert migrated_session.get(Counter, ("purchase_order", 2026)) is None


def test_empty_order_and_bad_notes_are_refused(migrated_session, user, order_request):
    for request in (
        replace(order_request, items=[]),
        replace(order_request, notes=None),
    ):
        with pytest.raises(InvalidInput):
            orders.save_order(migrated_session, user, request)


@pytest.mark.parametrize("day", [None, "2026-12-14", dt.datetime(2026, 12, 14)])
def test_invalid_dates_are_refused(migrated_session, user, order_request, day):
    with pytest.raises(InvalidInput, match="date"):
        orders.save_order(
            migrated_session, user, replace(order_request, order_date=day)
        )


def test_missing_records_and_wrong_company_are_refused(
    migrated_session, user, order_request
):
    with pytest.raises(NotFound):
        orders.save_order(
            migrated_session, user, replace(order_request, company_id=99999)
        )
    with pytest.raises(NotFound):
        orders.save_order(
            migrated_session,
            user,
            replace(order_request, items=[orders.OrderItem(99999, 2)]),
        )
    other = create_company(
        migrated_session, user, "13", CompanyDetails("Another company", "OTHER")
    )
    with pytest.raises(InvalidInput, match="company"):
        orders.save_order(
            migrated_session, user, replace(order_request, company_id=other.id)
        )
    assert migrated_session.scalars(select(PurchaseOrder)).all() == []


def test_numbering_is_independent_and_cancelled_numbers_are_not_reused(
    migrated_session, user, order_request
):
    first = orders.save_order(
        migrated_session, user, replace(order_request, order_date=dt.date(2027, 3, 31))
    )
    orders.cancel_order(migrated_session, user, first.id)
    second = orders.save_order(migrated_session, user, order_request)
    april = orders.save_order(
        migrated_session, user, replace(order_request, order_date=dt.date(2027, 4, 1))
    )
    assert (second.number, second.financial_year) == (2, 2026)
    assert (april.number, april.financial_year) == (1, 2027)
    assert next_number(migrated_session, CounterName.PURCHASE, DAY) == 1
    migrated_session.rollback()


def test_save_log_failure_rolls_back_lines_number_and_order(
    migrated_session, user, order_request, monkeypatch
):
    def fail(*args, **kwargs):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(orders.activity, "log", fail)
        with pytest.raises(RuntimeError, match="log unavailable"):
            orders.save_order(migrated_session, user, order_request)
    assert migrated_session.scalars(select(PurchaseOrder)).all() == []
    assert migrated_session.scalars(select(PurchaseOrderLine)).all() == []
    assert migrated_session.get(Counter, ("purchase_order", 2026)) is None
    assert orders.save_order(migrated_session, user, order_request).number == 1


def test_cancel_log_failure_rolls_back_status(
    migrated_session, migrated_engine, user, order_request, monkeypatch
):
    saved_id = orders.save_order(migrated_session, user, order_request).id

    def fail(*args, **kwargs):
        raise RuntimeError("log unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(orders.activity, "log", fail)
        with pytest.raises(RuntimeError):
            orders.cancel_order(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        assert reader.get(PurchaseOrder, saved_id).status == "OPEN"
    orders.cancel_order(migrated_session, user, saved_id)


def test_stale_session_cannot_cancel_twice(
    migrated_session, migrated_engine, user, order_request
):
    saved_id = orders.save_order(migrated_session, user, order_request).id
    user_id = user.id
    with Session(migrated_engine) as stale:
        order = orders.order_for_id(stale, saved_id)
        stale.commit()
        orders.cancel_order(migrated_session, user, saved_id)
        with pytest.raises(NotAllowed, match="already cancelled"):
            orders.cancel_order(stale, stale.get(User, user_id), order.id)
    assert (
        len(
            migrated_session.scalars(
                select(ActivityLog).where(ActivityLog.action == "Cancel purchase order")
            ).all()
        )
        == 1
    )


def test_missing_order_raises_plain_error(migrated_session, user):
    for call in (
        lambda: orders.order_for_id(migrated_session, 99999),
        lambda: orders.cancel_order(migrated_session, user, 99999),
        lambda: orders.order_print_data(migrated_session, 99999),
    ):
        with pytest.raises(NotFound):
            call()


def test_search_filters_dates_company_and_status(migrated_session, user, order_request):
    first = orders.save_order(migrated_session, user, order_request)
    second = orders.save_order(
        migrated_session,
        user,
        replace(order_request, order_date=DAY + dt.timedelta(days=1)),
    )
    orders.cancel_order(migrated_session, user, first.id)
    assert orders.search_orders(migrated_session) == [first, second]
    assert orders.search_orders(migrated_session, start=DAY, end=DAY) == [first]
    assert orders.search_orders(migrated_session, status="OPEN") == [second]
    assert orders.search_orders(migrated_session, status="CANCELLED") == [first]
    assert orders.search_orders(migrated_session, company_id=99999) == []
    assert orders.search_orders(
        migrated_session, company_id=order_request.company_id
    ) == [first, second]
    for filters in (
        {"status": "DELIVERED"},
        {"start": DAY + dt.timedelta(days=1), "end": DAY},
        {"start": "bad"},
    ):
        with pytest.raises(InvalidInput):
            orders.search_orders(migrated_session, **filters)


def test_printing_preserves_snapshots_after_master_changes_and_transfer(
    migrated_session, user, order_request, product, company
):
    request = replace(
        order_request,
        items=[orders.OrderItem(product.id, 20), orders.OrderItem(product.id, 10)],
    )
    saved_id = orders.save_order(migrated_session, user, request).id
    before = orders.order_print_data(migrated_session, saved_id)
    other = create_company(
        migrated_session, user, "13", CompanyDetails("Other company", "OTHER")
    )
    product.name = "Changed name"
    product.packing = "NEW PACK"
    company.name = "Changed company"
    migrated_session.commit()
    transfer_product(migrated_session, user, product.id, other.id)
    assert orders.order_print_data(migrated_session, saved_id) == before
    assert [line.quantity for line in before.lines] == [20, 10]
    orders.cancel_order(migrated_session, user, saved_id)
    assert orders.order_print_data(migrated_session, saved_id).status == "CANCELLED"


def test_order_does_not_change_existing_purchase_stock_or_latest_prices(
    migrated_session, migrated_engine, user, order_request, purchase_request
):
    purchase = entry.save_purchase(migrated_session, user, purchase_request)
    batch_id = purchase.lines[0].batch_id
    product_id = purchase.lines[0].product_id

    def inventory():
        with Session(migrated_engine) as reader:
            rows = [reader.get(Product, product_id), reader.get(Batch, batch_id)]
            values = [
                {
                    column.key: getattr(row, column.key)
                    for column in row.__table__.columns
                }
                for row in rows
            ]
            movements = list(
                reader.scalars(select(StockMovement.id).order_by(StockMovement.id))
            )
            return values, movements

    before = inventory()
    assert before[0][0]["stock"] == 8
    saved = orders.save_order(migrated_session, user, order_request)
    assert inventory() == before
    orders.cancel_order(migrated_session, user, saved.id)
    assert inventory() == before
