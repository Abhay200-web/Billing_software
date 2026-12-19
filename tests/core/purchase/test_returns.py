"""WP06-B3: purchase-linked stock reversals, saved amounts and atomic writes."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Product
from pharmacy.db.models.purchase import Purchase, PurchaseReturn, PurchaseReturnLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.taxes import update_tax
from pharmacy.services.numbering import CounterName, next_number
from pharmacy.services.purchase import entry, returns
from pharmacy.services.purchase.calculator import DiscountKind, TaxMode
from pharmacy.services.stock.batches import edit_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.transfer import transfer_product
from pharmacy.services.stock.verification import check_stock

D = Decimal
DAY = dt.date(2026, 12, 14)


@pytest.fixture
def saved_purchase(migrated_session, user, purchase_request):
    return entry.save_purchase(migrated_session, user, purchase_request)


@pytest.fixture
def return_request(saved_purchase):
    return returns.ReturnRequest(
        saved_purchase.id, DAY, [returns.ReturnItem(saved_purchase.lines[0].id, 2, 1)]
    )


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


@pytest.mark.parametrize("operation", ["preview", "save"])
@pytest.mark.parametrize("return_day", [dt.date(2020, 1, 1), dt.date(2026, 12, 12)])
def test_return_before_purchase_is_refused_without_side_effects(
    migrated_session,
    migrated_engine,
    user,
    saved_purchase,
    return_request,
    operation,
    return_day,
):
    request = replace(return_request, return_date=return_day)
    with Session(migrated_engine) as reader:
        batches_before = [
            columns(batch) for batch in reader.scalars(select(Batch).order_by(Batch.id))
        ]
        movements_before = [
            columns(row)
            for row in reader.scalars(select(StockMovement).order_by(StockMovement.id))
        ]
        logs_before = [
            columns(row)
            for row in reader.scalars(select(ActivityLog).order_by(ActivityLog.id))
        ]
    with pytest.raises(InvalidInput, match="before the purchase entry date"):
        if operation == "preview":
            returns.preview_return(migrated_session, request)
        else:
            returns.save_return(migrated_session, user, request)
    with Session(migrated_engine) as reader:
        assert reader.scalars(select(PurchaseReturn)).all() == []
        assert reader.scalars(select(PurchaseReturnLine)).all() == []
        assert (
            reader.scalars(
                select(Counter).where(Counter.name == "purchase_return")
            ).all()
            == []
        )
        assert [
            columns(batch) for batch in reader.scalars(select(Batch).order_by(Batch.id))
        ] == batches_before
        assert [
            columns(row)
            for row in reader.scalars(select(StockMovement).order_by(StockMovement.id))
        ] == movements_before
        assert [
            columns(row)
            for row in reader.scalars(select(ActivityLog).order_by(ActivityLog.id))
        ] == logs_before
        assert not reader.get(Purchase, saved_purchase.id).is_cancelled
        assert check_stock(reader) == []


@pytest.mark.parametrize("days_after_purchase", [0, 1])
def test_return_on_or_after_purchase_date_is_allowed(
    migrated_session, user, saved_purchase, return_request, days_after_purchase
):
    day = saved_purchase.entry_date + dt.timedelta(days=days_after_purchase)
    request = replace(return_request, return_date=day)
    preview = returns.preview_return(migrated_session, request)
    saved = returns.save_return(migrated_session, user, request)
    assert saved.return_date == day
    assert saved.net == preview.net
    assert saved.lines[0].batch.stock == 5
    assert check_stock(migrated_session) == []


@pytest.mark.parametrize("operation", ["preview", "save"])
def test_return_after_today_is_refused_without_side_effects(
    migrated_session, migrated_engine, user, return_request, operation
):
    request = replace(return_request, return_date=dt.date(2035, 1, 1))
    with pytest.raises(InvalidInput, match="cannot be after today"):
        if operation == "preview":
            returns.preview_return(migrated_session, request)
        else:
            returns.save_return(migrated_session, user, request)
    with Session(migrated_engine) as reader:
        assert reader.scalars(select(PurchaseReturn)).all() == []
        assert reader.scalars(select(PurchaseReturnLine)).all() == []
        assert (
            reader.scalars(
                select(Counter).where(Counter.name == "purchase_return")
            ).all()
            == []
        )
        assert check_stock(reader) == []


def test_return_dated_today_is_allowed_and_tomorrow_is_not(
    migrated_session, user, return_request
):
    today = DAY + dt.timedelta(days=1)
    tomorrow = replace(return_request, return_date=today + dt.timedelta(days=1))
    with pytest.raises(InvalidInput, match="cannot be after today"):
        returns.preview_return(migrated_session, tomorrow, today=today)
    on_today = replace(return_request, return_date=today)
    returns.preview_return(migrated_session, on_today, today=today)
    saved = returns.save_return(migrated_session, user, on_today, today=today)
    assert saved.return_date == today


def test_default_today_is_the_system_date(migrated_session, return_request):
    future = dt.date.today() + dt.timedelta(days=1)
    with pytest.raises(InvalidInput, match="cannot be after today"):
        returns.preview_return(
            migrated_session, replace(return_request, return_date=future)
        )


def test_preview_save_cancel_stock_history_and_activity(
    migrated_session, migrated_engine, user, saved_purchase, return_request, logged
):
    preview = returns.preview_return(migrated_session, return_request)
    assert (
        preview.gross,
        preview.discount,
        preview.taxable,
        preview.cgst,
        preview.sgst,
        preview.net,
    ) == tuple(map(D, ["66.70", "3.33", "63.37", "1.58", "1.58", "63.37"]))
    assert preview.lines[0].total == D("63.37")
    assert migrated_session.get(Counter, ("purchase_return", 2026)) is None
    assert migrated_session.scalars(select(PurchaseReturn)).all() == []
    assert saved_purchase.lines[0].batch.stock == 8
    saved = returns.save_return(migrated_session, user, return_request)
    saved_id, batch_id, product_id = (
        saved.id,
        saved.lines[0].batch_id,
        saved.lines[0].product_id,
    )
    before = columns(saved)
    line_before = [columns(line) for line in saved.lines]
    with Session(migrated_engine) as reader:
        read = returns.return_for_id(reader, saved_id)
        assert (
            read.number,
            read.financial_year,
            read.return_date,
            read.purchase_id,
        ) == (1, 2026, DAY, saved_purchase.id)
        assert (read.supplier_name, read.invoice_number, read.tax_mode) == (
            saved_purchase.supplier_name,
            saved_purchase.invoice_number,
            saved_purchase.tax_mode,
        )
        assert (
            reader.get(Batch, batch_id).stock,
            reader.get(Product, product_id).stock,
        ) == (5, 5)
        assert check_stock(reader) == []
    original_history = [
        columns(row)
        for row in migrated_session.scalars(
            select(StockMovement).order_by(StockMovement.id)
        )
    ]
    returns.cancel_return(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        read = returns.return_for_id(reader, saved_id)
        assert columns(read) == before | {"is_cancelled": True}
        assert [columns(line) for line in read.lines] == line_before
        assert (
            reader.get(Batch, batch_id).stock,
            reader.get(Product, product_id).stock,
        ) == (8, 8)
        history = list(reader.scalars(select(StockMovement).order_by(StockMovement.id)))
        assert [columns(row) for row in history[:2]] == original_history
        assert [(row.change, row.reason, row.reference) for row in history] == [
            (8, "Purchase", "2026/1"),
            (-3, "Purchase return", "2026/1"),
            (3, "Purchase return", "2026/1"),
        ]
        assert check_stock(reader) == []
    assert [row[2] for row in logged() if row[1] == "purchase_return"] == [
        "Save purchase return",
        "Cancel purchase return",
    ]


@pytest.mark.parametrize(
    ("paid", "free"),
    [
        (8, 0),
        (0, 2),
        (0, 0),
        (-1, 0),
        (True, 0),
        (1.5, 0),
        ("1", 0),
        (0, -1),
        (0, True),
        (2**63, 0),
    ],
)
def test_invalid_quantities_leave_stock_number_and_history_unchanged(
    migrated_session, user, return_request, paid, free
):
    request = replace(
        return_request,
        items=[
            returns.ReturnItem(return_request.items[0].purchase_line_id, paid, free)
        ],
    )
    with pytest.raises(InvalidInput):
        returns.save_return(migrated_session, user, request)
    assert migrated_session.get(Counter, ("purchase_return", 2026)) is None
    assert migrated_session.scalars(select(PurchaseReturn)).all() == []
    assert [row.change for row in migrated_session.scalars(select(StockMovement))] == [
        8
    ]


@pytest.mark.parametrize("bad_date", [None, "2026-12-14", dt.datetime(2026, 12, 14)])
def test_invalid_dates_are_plain_errors(
    migrated_session, user, return_request, bad_date
):
    with pytest.raises(InvalidInput):
        returns.save_return(
            migrated_session, user, replace(return_request, return_date=bad_date)
        )


def test_missing_cancelled_or_unrelated_sources_and_duplicate_lines(
    migrated_session, user, purchase_request, return_request
):
    with pytest.raises(NotFound):
        returns.save_return(
            migrated_session, user, replace(return_request, purchase_id=99999)
        )
    other = entry.save_purchase(
        migrated_session, user, replace(purchase_request, invoice_number="INV-2")
    )
    for items in (
        [],
        [returns.ReturnItem(other.lines[0].id, 1)],
        [returns.ReturnItem(99999, 1)],
        [return_request.items[0], return_request.items[0]],
    ):
        with pytest.raises(InvalidInput):
            returns.save_return(
                migrated_session, user, replace(return_request, items=items)
            )
    entry.cancel_purchase(migrated_session, user, return_request.purchase_id)
    with pytest.raises(NotAllowed, match="cancelled"):
        returns.save_return(migrated_session, user, return_request)


def test_return_refuses_insufficient_current_stock_atomically(
    migrated_session, user, saved_purchase, return_request
):
    with unit_of_work(migrated_session):
        post(
            migrated_session,
            [Movement(saved_purchase.lines[0].batch, -6)],
            Reason.SALE,
            "2026/1",
            DAY,
        )
    with pytest.raises(InvalidInput, match="Only 2 left"):
        returns.save_return(migrated_session, user, return_request)
    assert migrated_session.scalars(select(PurchaseReturn)).all() == []
    assert migrated_session.get(Counter, ("purchase_return", 2026)) is None
    assert check_stock(migrated_session) == []


def test_partial_returns_conserve_original_line_amounts_and_cancel_reopens_quantity(
    migrated_session, user, saved_purchase, return_request
):
    line = saved_purchase.lines[0]
    source_values = {name: getattr(line, name) for name in returns.AMOUNTS}
    partials = []
    for quantity in (1, 2, 4):
        request = replace(return_request, items=[returns.ReturnItem(line.id, quantity)])
        partials.append(returns.save_return(migrated_session, user, request))
    for name, original in source_values.items():
        assert sum((getattr(saved, name) for saved in partials), D(0)) == original
    assert sum((saved.net for saved in partials), D(0)) == D("221.78")
    assert saved_purchase.supplier_invoice_total == D("233.00")
    with pytest.raises(InvalidInput, match="quantity still available"):
        returns.save_return(
            migrated_session,
            user,
            replace(return_request, items=[returns.ReturnItem(line.id, 1)]),
        )
    returns.cancel_return(migrated_session, user, partials[0].id)
    again = returns.save_return(
        migrated_session,
        user,
        replace(return_request, items=[returns.ReturnItem(line.id, 1)]),
    )
    assert again.net == partials[0].net
    free = returns.save_return(
        migrated_session,
        user,
        replace(return_request, items=[returns.ReturnItem(line.id, 0, 1)]),
    )
    assert free.net == D(0)
    assert check_stock(migrated_session) == []


def test_active_return_blocks_edit_and_cancel_then_cancelled_history_survives_edit(
    migrated_session, migrated_engine, user, saved_purchase, return_request
):
    request = entry.request_for_purchase(migrated_session, saved_purchase.id)
    saved = returns.save_return(migrated_session, user, return_request)
    saved_id = saved.id
    snapshots = [columns(line) for line in saved.lines]
    with pytest.raises(NotAllowed, match="active returns"):
        entry.edit_purchase(migrated_session, user, saved_purchase.id, request)
    with pytest.raises(NotAllowed, match="active returns"):
        entry.cancel_purchase(migrated_session, user, saved_purchase.id)
    returns.cancel_return(migrated_session, user, saved_id)
    entry.edit_purchase(migrated_session, user, saved_purchase.id, request)
    with Session(migrated_engine) as reader:
        read = returns.return_for_id(reader, saved_id)
        assert read.is_cancelled
        assert [columns(line) for line in read.lines] == [
            row | {"purchase_line_id": None} for row in snapshots
        ]
    entry.cancel_purchase(migrated_session, user, saved_purchase.id)
    assert check_stock(migrated_session) == []


def test_search_excludes_cancelled_and_filters_purchase_and_supplier(
    migrated_session, user, saved_purchase, return_request
):
    first = returns.save_return(migrated_session, user, return_request)
    second = returns.save_return(
        migrated_session,
        user,
        replace(
            return_request,
            items=[returns.ReturnItem(return_request.items[0].purchase_line_id, 1)],
        ),
    )
    returns.cancel_return(migrated_session, user, first.id)
    assert returns.search_returns(migrated_session) == [second]
    assert returns.search_returns(migrated_session, include_cancelled=True) == [
        first,
        second,
    ]
    assert returns.search_returns(
        migrated_session,
        purchase_id=saved_purchase.id,
        supplier_id=saved_purchase.supplier_id,
    ) == [second]
    assert returns.search_returns(migrated_session, supplier_id=99999) == []
    assert returns.search_returns(migrated_session, purchase_id=99999) == []


def test_numbers_are_yearly_independent_and_never_reused(
    migrated_session, user, return_request
):
    saved = returns.save_return(migrated_session, user, return_request)
    returns.cancel_return(migrated_session, user, saved.id)
    second = returns.save_return(migrated_session, user, return_request)
    april = returns.save_return(
        migrated_session,
        user,
        replace(
            return_request,
            return_date=dt.date(2027, 4, 1),
            items=[returns.ReturnItem(return_request.items[0].purchase_line_id, 1)],
        ),
        today=dt.date(2027, 4, 2),
    )
    assert (second.financial_year, second.number) == (2026, 2)
    assert (april.financial_year, april.number) == (2027, 1)
    assert next_number(migrated_session, CounterName.RETURN, DAY) == 1
    migrated_session.rollback()


@pytest.mark.parametrize("operation", ["save", "cancel"])
def test_log_failure_rolls_back_document_stock_history_and_number(
    migrated_session, migrated_engine, user, return_request, monkeypatch, operation
):
    saved_id = None
    if operation == "cancel":
        saved_id = returns.save_return(migrated_session, user, return_request).id
    with Session(migrated_engine) as reader:
        before = [(row.id, row.stock) for row in reader.scalars(select(Batch))]
        history = [columns(row) for row in reader.scalars(select(StockMovement))]
        counter = reader.get(Counter, ("purchase_return", 2026))
        number = counter.last_number if counter else None

    def fail(*args, **kwargs):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(returns.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        if operation == "save":
            returns.save_return(migrated_session, user, return_request)
        else:
            returns.cancel_return(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        assert [(row.id, row.stock) for row in reader.scalars(select(Batch))] == before
        assert [
            columns(row) for row in reader.scalars(select(StockMovement))
        ] == history
        counter = reader.get(Counter, ("purchase_return", 2026))
        assert (counter.last_number if counter else None) == number
        if saved_id:
            assert not reader.get(PurchaseReturn, saved_id).is_cancelled
        else:
            assert reader.scalars(select(PurchaseReturn)).all() == []
            assert reader.scalars(select(PurchaseReturnLine)).all() == []
        assert check_stock(reader) == []


def test_second_line_post_failure_rolls_back_first_line(
    migrated_session, user, purchase_request, monkeypatch
):
    purchase = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[purchase_request.items[0], purchase_request.items[0]],
            supplier_invoice_total=D("465.72"),
        ),
    )
    request = returns.ReturnRequest(
        purchase.id, DAY, [returns.ReturnItem(line.id, 1) for line in purchase.lines]
    )
    real_post = returns.post

    def fail_after_first(session, movements, reason, reference, moved_on):
        real_post(session, movements[:1], reason, reference, moved_on)
        raise RuntimeError("second batch unavailable")

    monkeypatch.setattr(returns, "post", fail_after_first)
    with pytest.raises(RuntimeError):
        returns.save_return(migrated_session, user, request)
    assert [row.stock for row in migrated_session.scalars(select(Batch))] == [8, 8]
    assert migrated_session.scalars(select(PurchaseReturnLine)).all() == []
    assert check_stock(migrated_session) == []


def test_stale_session_cannot_cancel_twice(
    migrated_session, migrated_engine, user, return_request
):
    saved_id = returns.save_return(migrated_session, user, return_request).id
    user_id = user.id
    with Session(migrated_engine) as stale:
        returns.return_for_id(stale, saved_id)
        stale.commit()
        returns.cancel_return(migrated_session, user, saved_id)
        with pytest.raises(NotAllowed, match="already cancelled"):
            returns.cancel_return(stale, stale.get(User, user_id), saved_id)
    assert (
        len(
            list(
                migrated_session.scalars(
                    select(ActivityLog).where(
                        ActivityLog.action == "Cancel purchase return"
                    )
                )
            )
        )
        == 1
    )


def test_concurrent_returns_cannot_exceed_original_quantity(
    migrated_session, migrated_engine, user, saved_purchase
):
    purchase_id, line_id, user_id = (
        saved_purchase.id,
        saved_purchase.lines[0].id,
        user.id,
    )
    barrier = Barrier(2)

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            try:
                saved = returns.save_return(
                    writer,
                    actor,
                    returns.ReturnRequest(
                        purchase_id, DAY, [returns.ReturnItem(line_id, 7)]
                    ),
                )
                return saved.id
            except InvalidInput:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(result is not None for result in results) == 1
    with Session(migrated_engine) as reader:
        assert len(list(reader.scalars(select(PurchaseReturn)))) == 1
        assert check_stock(reader) == []


def test_saved_snapshots_and_latest_prices_survive_batch_master_changes_and_transfer(
    migrated_session, migrated_engine, user, saved_purchase, return_request, product
):
    source = saved_purchase.lines[0]
    original = {
        name: getattr(source, name)
        for name in (
            "batch_no",
            "expiry_date",
            "mrp",
            "purchase_rate",
            "sales_rate",
            "ptr",
            "cgst_percent",
            "sgst_percent",
            "igst_percent",
        )
    }
    edit_batch(
        migrated_session,
        user,
        source.batch_id,
        "EDITED-BATCH",
        expiry_date=dt.date(2030, 1, 31),
        prices=entry.ProductPrices(D(80), D(60), D(70), D(75)),
    )
    other = create_company(
        migrated_session, user, "13", CompanyDetails("Other company", "OTHER")
    )
    transfer_product(migrated_session, user, product.id, other.id)
    update_tax(migrated_session, user, product.tax_id, "Changed GST", D("7"))
    prices_before = tuple(
        getattr(product, name) for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
    )
    saved = returns.save_return(migrated_session, user, return_request)
    saved_id = saved.id
    with Session(migrated_engine) as reader:
        read = returns.return_for_id(reader, saved_id)
        assert {name: getattr(read.lines[0], name) for name in original} == original
        assert read.lines[0].product.company_id == other.id
    edit_batch(
        migrated_session,
        user,
        source.batch_id,
        "EDITED-AGAIN",
        expiry_date=dt.date(2031, 1, 31),
        prices=entry.ProductPrices(D(90), D(70), D(80), D(85)),
    )
    returns.cancel_return(migrated_session, user, saved_id)
    assert (
        tuple(
            getattr(product, name)
            for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
        )
        == prices_before
    )
    with Session(migrated_engine) as reader:
        read = returns.return_for_id(reader, saved_id)
        assert {name: getattr(read.lines[0], name) for name in original} == original


def test_full_igst_return_excludes_freight_and_invoice_adjustment(
    migrated_session, user, purchase_request
):
    purchase = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            tax_mode=TaxMode.IGST,
            other_charges=D("10.00"),
            supplier_invoice_total=D("243.00"),
        ),
    )
    saved = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            purchase.id, DAY, [returns.ReturnItem(purchase.lines[0].id, 7, 1)]
        ),
    )
    assert (saved.cgst, saved.sgst, saved.igst, saved.net) == tuple(
        map(D, ["0", "0", "11.09", "221.78"])
    )


def test_free_only_purchase_return_has_no_money(
    migrated_session, user, purchase_request
):
    item = replace(
        purchase_request.items[0], quantity=0, free_quantity=5, discount_value=D(0)
    )
    purchase = entry.save_purchase(
        migrated_session,
        user,
        replace(purchase_request, items=[item], supplier_invoice_total=D(0)),
    )
    saved = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            purchase.id, DAY, [returns.ReturnItem(purchase.lines[0].id, 0, 5)]
        ),
    )
    assert saved.net == D(0)
    assert saved.lines[0].batch.stock == 0


def test_fixed_discount_last_return_takes_remaining_paise(
    migrated_session, user, purchase_request
):
    item = replace(
        purchase_request.items[0],
        quantity=3,
        free_quantity=0,
        prices=entry.ProductPrices(D(2), D(1), D(1), D(1)),
        discount_kind=DiscountKind.AMOUNT,
        discount_value=D("0.02"),
    )
    purchase = entry.save_purchase(
        migrated_session,
        user,
        replace(purchase_request, items=[item], supplier_invoice_total=D("3.12")),
    )
    results = [
        returns.save_return(
            migrated_session,
            user,
            returns.ReturnRequest(
                purchase.id, DAY, [returns.ReturnItem(purchase.lines[0].id, 1)]
            ),
        )
        for _ in range(3)
    ]
    assert [saved.discount for saved in results] == [D("0.01"), D("0.01"), D("0.00")]
    assert sum((saved.net for saved in results), D(0)) == D("2.98")


@pytest.mark.parametrize("mode", list(TaxMode))
def test_five_products_return_only_product_price_and_keep_gst_reference(
    migrated_session, migrated_engine, user, purchase_request, mode
):
    item = replace(
        purchase_request.items[0],
        quantity=5,
        free_quantity=0,
        prices=entry.ProductPrices(D("150"), D("100"), D("120"), D("130")),
        discount_value=D(0),
    )
    purchase = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[item],
            tax_mode=mode,
            supplier_invoice_total=D("525.00"),
        ),
    )
    request = returns.ReturnRequest(
        purchase.id, DAY, [returns.ReturnItem(purchase.lines[0].id, 5)]
    )
    preview = returns.preview_return(migrated_session, request)
    assert preview.net == D("500.00")
    assert preview.lines[0].total == D("500.00")
    assert preview.cgst + preview.sgst + preview.igst == D("25.00")
    saved_id = returns.save_return(migrated_session, user, request).id
    with Session(migrated_engine) as reader:
        saved = returns.return_for_id(reader, saved_id)
        assert saved.net == D("500.00")
        assert saved.lines[0].total == D("500.00")
        assert saved.cgst + saved.sgst + saved.igst == D("25.00")
    returns.cancel_return(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        saved = returns.return_for_id(reader, saved_id)
        assert saved.net == D("500.00")
        assert saved.lines[0].batch.stock == 5


def test_missing_return_is_plain_error(migrated_session, user):
    with pytest.raises(NotFound):
        returns.return_for_id(migrated_session, 99999)
    with pytest.raises(NotFound):
        returns.cancel_return(migrated_session, user, 99999)


def test_concurrent_cancellations_restore_stock_only_once(
    migrated_session, migrated_engine, user, return_request
):
    saved_id = returns.save_return(migrated_session, user, return_request).id
    user_id = user.id
    barrier = Barrier(2)

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            try:
                returns.cancel_return(writer, actor, saved_id)
                return True
            except NotAllowed:
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    with Session(migrated_engine) as reader:
        assert [batch.stock for batch in reader.scalars(select(Batch))] == [8]
        assert len(list(reader.scalars(select(StockMovement)))) == 3
        assert check_stock(reader) == []
