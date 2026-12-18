"""WP08-B1: saved sales returns, limits, stock and historical snapshots."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.sales import SalesReturn, SalesReturnLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.billing.bills import (
    BillRequest,
    SaleItem,
    cancel_bill,
    edit_bill,
)
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.receipts.receipts import (
    ReceiptRequest,
    amount_owed,
    save_receipt,
)
from pharmacy.services.returns import sales_returns as returns
from pharmacy.services.returns.sales_calculator import ReturnQuantity
from pharmacy.services.stock.batches import edit_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.transfer import transfer_product
from pharmacy.services.stock.verification import check_stock
from tests.core.billing import conftest as billing

add, save, hospital = billing.add, billing.save, billing.hospital
DAY = billing.TODAY
D = Decimal


@pytest.fixture
def sold(add, save):
    batch = add("ORIGINAL", 20)
    bill = save(10)
    return bill, batch


@pytest.fixture
def return_request(sold):
    bill, _ = sold
    return returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(bill.lines[0].id, 2)])


def test_save_and_cancel_persist_value_stock_and_audit(
    migrated_session, migrated_engine, user, sold, return_request, logged
):
    bill, batch = sold
    before_received = bill.amount_received
    saved = returns.save_return(migrated_session, user, return_request)
    assert (saved.product_value, saved.cgst, saved.sgst, saved.net) == (
        D(200),
        D(0),
        D(0),
        D(200),
    )
    assert not saved.full_bill
    assert (batch.stock, batch.product.stock) == (12, 12)
    assert bill.amount_received == before_received
    assert check_stock(migrated_session) == []
    with Session(migrated_engine) as reader:
        copy = returns.return_for_id(reader, saved.id)
        assert copy.net == D(200)
        assert copy.lines[0].quantity == 2
        assert copy.bill_number == bill.number
        assert copy.bill_financial_year == bill.financial_year
        assert copy.customer_name == bill.customer_name
    returns.cancel_return(migrated_session, user, saved.id)
    assert (batch.stock, batch.product.stock) == (10, 10)
    assert saved.is_cancelled
    assert saved.lines[0].total == D(200)
    movements = list(
        migrated_session.scalars(
            select(StockMovement).where(
                StockMovement.reason == Reason.SALES_RETURN.value
            )
        )
    )
    assert [row.change for row in movements] == [2, -2]
    assert [row.reference for row in movements] == [f"2026/{saved.number}"] * 2
    assert check_stock(migrated_session) == []
    assert [row[2] for row in logged() if row[1] == "sales_return"] == [
        "Save sales return",
        "Cancel sales return",
    ]


def test_preview_reads_saved_values_without_writes(
    migrated_session, migrated_engine, sold, return_request
):
    statements = []

    def record(connection, cursor, statement, parameters, context, many):
        statements.append(statement.lstrip().split()[0].upper())

    event.listen(migrated_engine, "before_cursor_execute", record)
    try:
        amounts = returns.preview_return(migrated_session, return_request)
    finally:
        event.remove(migrated_engine, "before_cursor_execute", record)
    assert amounts.net == D(200)
    assert not {"INSERT", "UPDATE", "DELETE"}.intersection(statements)
    assert returns.search_returns(migrated_session) == []
    assert sold[1].stock == 10


def test_whole_bill_includes_gst_and_split_returns_never_catch_up(
    migrated_session, user, sold, return_request
):
    bill, _ = sold
    whole = replace(return_request, items=[ReturnQuantity(bill.lines[0].id, 10)])
    full = returns.save_return(migrated_session, user, whole)
    assert full.full_bill
    assert (full.product_value, full.cgst, full.sgst, full.net) == (
        D(1000),
        D(25),
        D(25),
        bill.net,
    )
    returns.cancel_return(migrated_session, user, full.id)
    first = returns.save_return(migrated_session, user, return_request)
    last = returns.save_return(
        migrated_session,
        user,
        replace(return_request, items=[ReturnQuantity(bill.lines[0].id, 8)]),
    )
    assert first.net + last.net == D(1000)
    assert not first.full_bill and not last.full_bill
    assert last.cgst == last.sgst == D(0)


@pytest.mark.parametrize(
    "items",
    [
        [],
        [(0, 11, 0)],
        [(0, 0, 1)],
        [(0, 0, 0)],
        [(0, -1, 0)],
        [(0, True, 0)],
        [(0, 1.5, 0)],
        [(99999, 1, 0)],
        [(0, 1, 0), (0, 1, 0)],
    ],
)
def test_invalid_items_leave_documents_stock_numbers_and_logs_unchanged(
    migrated_session, user, sold, return_request, items
):
    bill, batch = sold
    before = list(migrated_session.scalars(select(ActivityLog)))
    history = list(migrated_session.scalars(select(StockMovement)))
    invalid = replace(
        return_request,
        items=[
            ReturnQuantity(bill.lines[0].id if key == 0 else key, paid, free)
            for key, paid, free in items
        ],
    )
    with pytest.raises(InvalidInput):
        returns.preview_return(migrated_session, invalid)
    with pytest.raises(InvalidInput):
        returns.save_return(migrated_session, user, invalid)
    assert batch.stock == 10
    assert list(migrated_session.scalars(select(SalesReturn))) == []
    assert list(migrated_session.scalars(select(SalesReturnLine))) == []
    assert migrated_session.get(Counter, ("return", 2026)) is None
    assert list(migrated_session.scalars(select(ActivityLog))) == before
    assert list(migrated_session.scalars(select(StockMovement))) == history


def test_prior_returns_limit_paid_and_free_quantities(
    migrated_session, user, add, save
):
    batch = add("FREE", 20)
    bill = save(5, items=[SaleItem(batch.product_id, 5, free_quantity=2)])
    item = bill.lines[0]
    first = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(item.id, 2, 1)]),
    )
    for paid, free in [(4, 0), (0, 2)]:
        with pytest.raises(InvalidInput, match="exceeds"):
            returns.save_return(
                migrated_session,
                user,
                returns.ReturnRequest(
                    bill.id, DAY, [ReturnQuantity(item.id, paid, free)]
                ),
            )
    last = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(item.id, 3, 1)]),
    )
    assert first.net + last.net == D(500)
    assert batch.stock == 20


def test_free_only_return_restores_stock_without_money(
    migrated_session, user, add, save
):
    batch = add("GIFT", 20)
    bill = save(5, items=[SaleItem(batch.product_id, 5, free_quantity=2)])
    saved = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(bill.lines[0].id, 0, 2)]),
    )
    assert saved.net == D(0)
    assert batch.stock == 15


def test_discount_rounding_and_remaining_paise_come_from_saved_bill(
    migrated_session, user, add, save
):
    batch = add("PAISE", 10, rate="0.99")
    bill = save(3, bill_discount=D("0.01"))
    assert bill.rounding != D(0)
    amounts = []
    for _ in range(3):
        saved = returns.save_return(
            migrated_session,
            user,
            returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(bill.lines[0].id, 1)]),
        )
        amounts.append(saved.net)
    assert sum(amounts, D(0)) == bill.taxable - bill.bill_discount + bill.rounding
    assert batch.stock == 10


def test_snapshots_survive_batch_changes_before_and_after_return(
    migrated_session, user, sold, return_request
):
    bill, batch = sold
    source = bill.lines[0]
    original = (source.batch_no, source.expiry_date, source.mrp, source.rate)
    prices = ProductPrices(D(200), D(100), D(180), D(150))
    edit_batch(migrated_session, user, batch.id, "NEW", dt.date(2031, 1, 31), prices)
    saved = returns.save_return(migrated_session, user, return_request)
    edit_batch(migrated_session, user, batch.id, "NEWER", dt.date(2032, 1, 31), prices)
    migrated_session.expire_all()
    line = returns.return_for_id(migrated_session, saved.id).lines[0]
    assert (line.batch_no, line.expiry_date, line.mrp, line.rate) == original
    assert line.total == D(200)


@pytest.mark.parametrize("operation", ["edit", "cancel"])
def test_active_returns_block_bill_changes_until_cancelled(
    migrated_session, user, sold, return_request, operation
):
    bill, batch = sold
    saved = returns.save_return(migrated_session, user, return_request)
    edit = BillRequest(
        DAY, True, [SaleItem(batch.product_id, 10)], customer_name=bill.customer_name
    )

    def change():
        if operation == "edit":
            return edit_bill(migrated_session, user, bill.id, edit, today=DAY)
        return cancel_bill(migrated_session, user, bill.id)

    with pytest.raises(NotAllowed, match="active sales returns"):
        change()
    returns.cancel_return(migrated_session, user, saved.id)
    change()
    migrated_session.expire_all()
    historical = returns.return_for_id(migrated_session, saved.id)
    assert historical.is_cancelled
    assert historical.lines[0].batch_no == "ORIGINAL"
    assert historical.lines[0].total == D(200)
    if operation == "edit":
        assert historical.lines[0].bill_line_id is None


def test_cancel_refuses_if_returned_stock_has_been_sold(
    migrated_session, user, sold, return_request
):
    _, batch = sold
    saved = returns.save_return(migrated_session, user, return_request)
    post(migrated_session, [Movement(batch, -12)], Reason.SALE, "2026/OTHER", DAY)
    migrated_session.commit()
    history = list(migrated_session.scalars(select(StockMovement)))
    with pytest.raises(InvalidInput, match="Only 0"):
        returns.cancel_return(migrated_session, user, saved.id)
    assert not returns.return_for_id(migrated_session, saved.id).is_cancelled
    assert batch.stock == 0
    assert list(migrated_session.scalars(select(StockMovement))) == history


@pytest.mark.parametrize("operation", ["save", "cancel"])
def test_log_failure_rolls_back_stock_return_and_number(
    migrated_session, user, sold, return_request, monkeypatch, operation
):
    saved = (
        returns.save_return(migrated_session, user, return_request)
        if operation == "cancel"
        else None
    )
    batch = sold[1]
    before = batch.stock
    history = list(migrated_session.scalars(select(StockMovement)))

    def fail(*args):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(returns.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        if saved:
            returns.cancel_return(migrated_session, user, saved.id)
        else:
            returns.save_return(migrated_session, user, return_request)
    assert batch.stock == before
    assert list(migrated_session.scalars(select(StockMovement))) == history
    if saved:
        assert not returns.return_for_id(migrated_session, saved.id).is_cancelled
    else:
        assert list(migrated_session.scalars(select(SalesReturn))) == []
        assert migrated_session.get(Counter, ("return", 2026)) is None


def test_yearly_numbers_and_cancelled_returns_do_not_use_remaining_quantities(
    migrated_session, user, sold, return_request
):
    first = returns.save_return(migrated_session, user, return_request)
    returns.cancel_return(migrated_session, user, first.id)
    second = returns.save_return(migrated_session, user, return_request)
    returns.cancel_return(migrated_session, user, second.id)
    third = returns.save_return(
        migrated_session,
        user,
        replace(return_request, return_date=dt.date(2027, 4, 1)),
        today=dt.date(2027, 4, 1),
    )
    assert (first.number, second.number, third.number, third.financial_year) == (
        1,
        2,
        1,
        2027,
    )
    assert returns.search_returns(migrated_session, bill_id=sold[0].id) == [third]
    assert returns.search_returns(migrated_session, customer_id=99999) == []
    assert returns.search_returns(migrated_session, include_cancelled=True) == [
        first,
        second,
        third,
    ]


def test_missing_and_cancelled_bill_and_missing_return(
    migrated_session, user, sold, return_request
):
    with pytest.raises(NotFound, match="original bill"):
        returns.save_return(migrated_session, user, replace(return_request, bill_id=-1))
    cancel_bill(migrated_session, user, sold[0].id)
    with pytest.raises(NotAllowed, match="cancelled"):
        returns.save_return(migrated_session, user, return_request)
    with pytest.raises(NotFound, match="sales return"):
        returns.return_for_id(migrated_session, -1)
    with pytest.raises(NotFound, match="sales return"):
        returns.cancel_return(migrated_session, user, -1)


@pytest.mark.parametrize("day", [None, "2026-12-12", dt.datetime(2026, 12, 12)])
def test_invalid_return_dates(migrated_session, user, return_request, day):
    with pytest.raises(InvalidInput):
        returns.save_return(
            migrated_session, user, replace(return_request, return_date=day)
        )


def test_concurrent_returns_cannot_exceed_original_sale(
    migrated_session, migrated_engine, user, sold, return_request
):
    bill, _ = sold
    user_id = user.id
    return_request = replace(
        return_request, items=[ReturnQuantity(bill.lines[0].id, 6)]
    )
    barrier = Barrier(2)

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            try:
                return returns.save_return(writer, actor, return_request).id
            except InvalidInput:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(value is not None for value in result) == 1
    assert (
        sum(
            line.quantity
            for saved in returns.search_returns(migrated_session)
            for line in saved.lines
        )
        == 6
    )
    assert check_stock(migrated_session) == []


def test_stale_session_cannot_cancel_twice(
    migrated_session, migrated_engine, user, return_request, sold
):
    saved = returns.save_return(migrated_session, user, return_request)
    with Session(migrated_engine) as stale:
        actor = stale.get(User, user.id)
        returns.return_for_id(stale, saved.id)
        stale.commit()
        returns.cancel_return(migrated_session, user, saved.id)
        with pytest.raises(NotAllowed, match="already cancelled"):
            returns.cancel_return(stale, actor, saved.id)
    assert sold[1].stock == 10


def test_whole_bill_requires_every_original_batch_line(
    migrated_session, user, add, save
):
    first_batch = add("FIRST", 2)
    second_batch = add("SECOND", 3)
    bill = save(5)
    assert len(bill.lines) == 2
    first_line = bill.lines[0]
    partial = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(first_line.id, 2)]),
    )
    assert not partial.full_bill
    assert partial.net == D(200)
    returns.cancel_return(migrated_session, user, partial.id)
    full = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            bill.id,
            DAY,
            [ReturnQuantity(line.id, line.quantity) for line in bill.lines],
        ),
    )
    assert full.full_bill
    assert full.net == bill.net
    assert (first_batch.stock, second_batch.stock) == (2, 3)


def test_credit_return_records_value_while_settlement_remains_separate(
    migrated_session, user, add, save, hospital
):
    add("CREDIT", 10)
    bill = save(5, is_cash=False, customer_id=hospital.id)
    receipt = save_receipt(
        migrated_session, user, ReceiptRequest(DAY, hospital.id, D(20))
    )
    owed = amount_owed(migrated_session, hospital.id)
    saved = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(bill.id, DAY, [ReturnQuantity(bill.lines[0].id, 2)]),
    )
    assert saved.customer_id == hospital.id
    assert not saved.is_cash
    assert returns.search_returns(migrated_session, customer_id=hospital.id) == [saved]
    assert bill.amount_received == receipt.amount == D(20)
    assert amount_owed(migrated_session, hospital.id) == owed
    returns.cancel_return(migrated_session, user, saved.id)
    assert bill.amount_received == D(20)
    assert amount_owed(migrated_session, hospital.id) == owed


def test_saved_return_follows_product_transfer(
    migrated_session, user, sold, return_request
):
    saved = returns.save_return(migrated_session, user, return_request)
    batch = sold[1]
    original_product_id = batch.product_id
    new_company = create_company(
        migrated_session, user, "13", CompanyDetails("Other sample company", "OTHER")
    )
    transfer = transfer_product(
        migrated_session, user, original_product_id, new_company.id
    )
    migrated_session.expire_all()
    line = returns.return_for_id(migrated_session, saved.id).lines[0]
    assert line.product_id == original_product_id
    assert line.product.code == transfer.new_code
    assert line.product.company_id == new_company.id
    assert line.batch_no == "ORIGINAL"
    assert line.total == D(200)


def test_failed_multibatch_cancellation_rolls_back_earlier_stock_movements(
    migrated_session, user, add, save
):
    first_batch = add("FIRST", 2)
    second_batch = add("SECOND", 3)
    bill = save(5)
    saved = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            bill.id,
            DAY,
            [ReturnQuantity(line.id, line.quantity) for line in bill.lines],
        ),
    )
    post(migrated_session, [Movement(second_batch, -3)], Reason.SALE, "OTHER", DAY)
    migrated_session.commit()
    history = list(migrated_session.scalars(select(StockMovement)))
    logs = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput, match="Only 0"):
        returns.cancel_return(migrated_session, user, saved.id)
    assert (first_batch.stock, second_batch.stock) == (2, 0)
    assert first_batch.product.stock == 2
    assert not returns.return_for_id(migrated_session, saved.id).is_cancelled
    assert list(migrated_session.scalars(select(StockMovement))) == history
    assert list(migrated_session.scalars(select(ActivityLog))) == logs
    assert check_stock(migrated_session) == []


@pytest.mark.parametrize("operation", ["preview", "save"])
@pytest.mark.parametrize(
    ("return_date", "message"),
    [
        (dt.date(2025, 1, 1), "before the original bill date"),
        (DAY - dt.timedelta(days=1), "before the original bill date"),
        (DAY + dt.timedelta(days=3), "after today"),
        (dt.date(2035, 1, 1), "after today"),
    ],
)
def test_return_date_limits_leave_stock_numbers_documents_and_logs_unchanged(
    migrated_session, user, sold, return_request, operation, return_date, message
):
    bill, batch = sold
    history = list(migrated_session.scalars(select(StockMovement)))
    logs = list(migrated_session.scalars(select(ActivityLog)))
    received = bill.amount_received
    invalid = replace(return_request, return_date=return_date)
    today = DAY + dt.timedelta(days=2)
    with pytest.raises(InvalidInput, match=message):
        if operation == "preview":
            returns.preview_return(migrated_session, invalid, today=today)
        else:
            returns.save_return(migrated_session, user, invalid, today=today)
    assert (batch.stock, batch.product.stock) == (10, 10)
    assert bill.amount_received == received
    assert list(migrated_session.scalars(select(SalesReturn))) == []
    assert list(migrated_session.scalars(select(SalesReturnLine))) == []
    assert list(migrated_session.scalars(select(StockMovement))) == history
    assert list(migrated_session.scalars(select(ActivityLog))) == logs
    assert migrated_session.get(Counter, ("return", 2024)) is None
    assert migrated_session.get(Counter, ("return", 2026)) is None
    assert migrated_session.get(Counter, ("return", 2034)) is None


@pytest.mark.parametrize("days_after_bill", [0, 1, 2])
def test_return_dates_from_bill_date_through_today_are_accepted(
    migrated_session, user, return_request, days_after_bill
):
    request = replace(
        return_request, return_date=DAY + dt.timedelta(days=days_after_bill)
    )
    today = DAY + dt.timedelta(days=2)
    preview = returns.preview_return(migrated_session, request, today=today)
    saved = returns.save_return(migrated_session, user, request, today=today)
    assert saved.return_date == request.return_date
    assert saved.net == preview.net == D(200)
    assert saved.number == 1


@pytest.mark.parametrize("operation", ["preview", "save"])
def test_future_return_is_refused_using_default_system_date(
    migrated_session, user, return_request, operation
):
    request = replace(
        return_request, return_date=dt.date.today() + dt.timedelta(days=1)
    )
    with pytest.raises(InvalidInput, match="after today"):
        if operation == "preview":
            returns.preview_return(migrated_session, request)
        else:
            returns.save_return(migrated_session, user, request)
