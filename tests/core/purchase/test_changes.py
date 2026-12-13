"""WP06-B2: edits and cancellation reverse stock atomically and retain numbers."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Product, Tax
from pharmacy.db.models.purchase import Purchase
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters import products, taxes
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.purchase import entry
from pharmacy.services.stock.batches import edit_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import check_stock

D = Decimal


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


@pytest.fixture
def saved_purchase(migrated_session, user, purchase_request):
    return entry.save_purchase(migrated_session, user, purchase_request)


def test_cancel_retains_document_reverses_paid_and_free_stock_and_keeps_number(
    migrated_session, migrated_engine, user, saved_purchase, purchase_request, logged
):
    before = columns(saved_purchase)
    lines = [columns(line) for line in saved_purchase.lines]
    original = columns(migrated_session.scalars(select(StockMovement)).one())
    purchase_id = saved_purchase.id
    entry.cancel_purchase(migrated_session, user, purchase_id)
    with Session(migrated_engine) as reader:
        cancelled = reader.get(Purchase, purchase_id)
        assert columns(cancelled) == before | {"is_cancelled": True}
        assert [columns(line) for line in cancelled.lines] == lines
        assert (cancelled.lines[0].batch.stock, cancelled.lines[0].product.stock) == (
            0,
            0,
        )
        movements = list(
            reader.scalars(select(StockMovement).order_by(StockMovement.id))
        )
        assert columns(movements[0]) == original
        assert [
            (row.change, row.reason, row.reference, row.moved_on) for row in movements
        ] == [
            (8, "Purchase", "2026/1", purchase_request.entry_date),
            (-8, "Purchase", "2026/1", purchase_request.entry_date),
        ]
        assert check_stock(reader) == []
        assert entry.search_purchases(reader) == []
        assert entry.search_purchases(reader, include_cancelled=True) == [cancelled]
    assert logged()[-1][1:3] == ("purchase", "Cancel purchase")
    assert entry.save_purchase(migrated_session, user, purchase_request).number == 2


@pytest.mark.parametrize("operation", ["cancel", "edit"])
def test_cancelled_purchase_cannot_be_changed(
    migrated_session, user, saved_purchase, purchase_request, logged, operation
):
    purchase_id = saved_purchase.id
    entry.cancel_purchase(migrated_session, user, purchase_id)
    logs = logged()
    with pytest.raises(NotAllowed, match="cancelled"):
        if operation == "cancel":
            entry.cancel_purchase(migrated_session, user, purchase_id)
        else:
            entry.edit_purchase(migrated_session, user, purchase_id, purchase_request)
    assert len(list(migrated_session.scalars(select(StockMovement)))) == 2
    assert logged() == logs


@pytest.mark.parametrize("operation", ["cancel", "edit"])
def test_missing_purchase(migrated_session, user, purchase_request, operation):
    with pytest.raises(NotFound):
        if operation == "cancel":
            entry.cancel_purchase(migrated_session, user, 999999)
        else:
            entry.edit_purchase(migrated_session, user, 999999, purchase_request)


@pytest.mark.parametrize("quantity,total,stock", [(3, "99.81", 4), (10, "332.66", 11)])
def test_edit_replaces_stock_and_keeps_id_number_and_creation_time(
    migrated_session,
    migrated_engine,
    user,
    saved_purchase,
    quantity,
    total,
    stock,
    logged,
):
    purchase_id, number, created_at = (
        saved_purchase.id,
        saved_purchase.number,
        saved_purchase.created_at,
    )
    old_batch_id = saved_purchase.lines[0].batch_id
    request = entry.request_for_purchase(migrated_session, purchase_id)
    revised = replace(
        request,
        invoice_number="Corrected",
        invoice_date=dt.date(2026, 12, 11),
        items=[replace(request.items[0], quantity=quantity)],
        supplier_invoice_total=D(total),
    )
    entry.edit_purchase(migrated_session, user, purchase_id, revised)
    with Session(migrated_engine) as reader:
        saved = reader.get(Purchase, purchase_id)
        assert (saved.id, saved.number, saved.created_at, saved.invoice_number) == (
            purchase_id,
            number,
            created_at,
            "CORRECTED",
        )
        assert saved.invoice_date == revised.invoice_date
        assert saved.net == D(total)
        assert reader.get(Batch, old_batch_id).stock == 0
        assert saved.lines[0].batch_id != old_batch_id
        assert (saved.lines[0].batch.stock, saved.lines[0].product.stock) == (
            stock,
            stock,
        )
        assert [
            row.change
            for row in reader.scalars(select(StockMovement).order_by(StockMovement.id))
        ] == [8, -8, stock]
        assert reader.scalars(select(Counter)).one().last_number == 1
        assert check_stock(reader) == []
    assert logged()[-1][1:3] == ("purchase", "Edit purchase")


def test_edit_request_and_tax_rates_use_saved_snapshots(
    migrated_session, user, saved_purchase
):
    line = saved_purchase.lines[0]
    purchase_id = saved_purchase.id
    edit_batch(
        migrated_session,
        user,
        line.batch_id,
        "CHANGED",
        dt.date(2031, 1, 31),
        ProductPrices(D("90"), D("70"), D("80"), D("85")),
    )
    tax = migrated_session.scalars(select(Tax).where(Tax.code == "GST5")).one()
    taxes.update_tax(migrated_session, user, tax.id, "New rate", D("6"))
    request = entry.request_for_purchase(migrated_session, purchase_id)
    assert request.items[0].batch_no == "LOT-A"
    assert request.items[0].prices.purchase_rate == D("33.35")
    assert request.items[0].expiry_date == dt.date(2028, 12, 31)
    assert entry.preview_purchase(
        migrated_session, request, purchase_id=purchase_id
    ).calculated_total == D("232.86")
    edited = entry.edit_purchase(migrated_session, user, purchase_id, request)
    assert (edited.lines[0].cgst_percent, edited.lines[0].sgst_percent) == (
        D("2.5"),
        D("2.5"),
    )
    assert edited.calculated_total == D("232.86")


def test_edit_can_explicitly_select_a_different_tax_code(
    migrated_session, user, saved_purchase
):
    request = entry.request_for_purchase(migrated_session, saved_purchase.id)
    revised = replace(
        request,
        items=[replace(request.items[0], tax_code="GST18")],
        supplier_invoice_total=D("261.70"),
    )
    edited = entry.edit_purchase(migrated_session, user, saved_purchase.id, revised)
    assert edited.lines[0].cgst_percent == D("9")
    assert edited.net == D("261.70")


def test_editing_older_purchase_always_updates_prices(
    migrated_session, user, saved_purchase, purchase_request, purchase_item, product
):
    old_id = saved_purchase.id
    entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            entry_date=dt.date(2026, 12, 14),
            invoice_number="INV-2",
            items=[
                replace(
                    purchase_item, prices=replace(purchase_item.prices, mrp=D("70"))
                )
            ],
        ),
    )
    request = entry.request_for_purchase(migrated_session, old_id)
    revised = replace(
        request,
        items=[
            replace(
                request.items[0], prices=replace(request.items[0].prices, mrp=D("99"))
            )
        ],
    )
    entry.edit_purchase(migrated_session, user, old_id, revised)
    assert product.mrp == D("99")


def test_cancel_restores_by_entry_date_not_save_order(
    migrated_session, user, purchase_request, purchase_item, product
):
    for day, mrp in [
        (dt.date(2026, 12, 13), "50"),
        (dt.date(2026, 12, 1), "70"),
        (dt.date(2026, 12, 15), "90"),
    ]:
        saved = entry.save_purchase(
            migrated_session,
            user,
            replace(
                purchase_request,
                entry_date=day,
                invoice_number=f"INV-{mrp}",
                items=[
                    replace(
                        purchase_item, prices=replace(purchase_item.prices, mrp=D(mrp))
                    )
                ],
            ),
        )
    assert product.mrp == D("90")
    entry.cancel_purchase(migrated_session, user, saved.id)
    assert product.mrp == D("50")


def test_cancel_uses_purchase_number_then_last_line_and_excludes_cancelled(
    migrated_session, user, purchase_request, purchase_item, product
):
    entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[
                purchase_item,
                replace(
                    purchase_item, prices=replace(purchase_item.prices, mrp=D("60"))
                ),
            ],
            supplier_invoice_total=D("465.72"),
        ),
    )
    second = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            invoice_number="INV-2",
            items=[
                replace(
                    purchase_item, prices=replace(purchase_item.prices, mrp=D("70"))
                )
            ],
        ),
    )
    third = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            invoice_number="INV-3",
            items=[
                replace(
                    purchase_item, prices=replace(purchase_item.prices, mrp=D("80"))
                )
            ],
        ),
    )
    entry.cancel_purchase(migrated_session, user, third.id)
    assert product.mrp == D("70")
    entry.cancel_purchase(migrated_session, user, second.id)
    assert product.mrp == D("60")


def test_cancel_with_no_remaining_purchase_keeps_current_prices(
    migrated_session, user, saved_purchase, product
):
    prices = tuple(
        getattr(product, key) for key in ("mrp", "purchase_rate", "sales_rate", "ptr")
    )
    entry.cancel_purchase(migrated_session, user, saved_purchase.id)
    assert (
        tuple(
            getattr(product, key)
            for key in ("mrp", "purchase_rate", "sales_rate", "ptr")
        )
        == prices
    )


def test_removing_product_on_edit_keeps_its_prices(
    migrated_session, user, product, company, details, purchase_request, purchase_item
):
    other = products.create_product(migrated_session, user, company.id, "6", details)
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[purchase_item, replace(purchase_item, product_id=other.id)],
            supplier_invoice_total=D("465.72"),
        ),
    )
    request = entry.request_for_purchase(migrated_session, saved.id)
    entry.edit_purchase(
        migrated_session,
        user,
        saved.id,
        replace(request, items=[request.items[0]], supplier_invoice_total=D("233")),
    )
    assert other.mrp == D("50")
    assert other.stock == 0


@pytest.mark.parametrize("operation", ["cancel", "edit"])
def test_stock_already_used_refuses_and_rolls_back_all_products(
    migrated_session,
    migrated_engine,
    user,
    product,
    company,
    details,
    purchase_request,
    purchase_item,
    logged,
    operation,
):
    other = products.create_product(migrated_session, user, company.id, "6", details)
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[purchase_item, replace(purchase_item, product_id=other.id)],
            supplier_invoice_total=D("465.72"),
        ),
    )
    purchase_id = saved.id
    post(
        migrated_session,
        [Movement(saved.lines[1].batch, -1)],
        Reason.SALE,
        "test",
        purchase_request.entry_date,
    )
    migrated_session.commit()
    before, lines, logs = (
        columns(saved),
        [columns(line) for line in saved.lines],
        logged(),
    )
    with pytest.raises(InvalidInput, match="Only 7 left"):
        if operation == "cancel":
            entry.cancel_purchase(migrated_session, user, purchase_id)
        else:
            entry.edit_purchase(
                migrated_session,
                user,
                purchase_id,
                entry.request_for_purchase(migrated_session, purchase_id),
            )
    with Session(migrated_engine) as reader:
        saved = reader.get(Purchase, purchase_id)
        assert columns(saved) == before
        assert [columns(line) for line in saved.lines] == lines
        assert [line.batch.stock for line in saved.lines] == [8, 7]
        assert len(list(reader.scalars(select(StockMovement)))) == 3
        assert check_stock(reader) == []
    assert logged() == logs


@pytest.mark.parametrize("operation", ["cancel", "edit"])
def test_logging_failure_restores_document_lines_stock_prices_and_counter(
    migrated_session,
    migrated_engine,
    user,
    saved_purchase,
    product,
    logged,
    monkeypatch,
    operation,
):
    purchase_id = saved_purchase.id
    before, lines, prices = (
        columns(saved_purchase),
        [columns(line) for line in saved_purchase.lines],
        columns(product),
    )
    request = entry.request_for_purchase(migrated_session, purchase_id)
    logs = logged()
    real_log = entry.activity.log

    def fail(*args, **kwargs):
        real_log(*args, **kwargs)
        migrated_session.flush()
        raise RuntimeError("Log failure")

    monkeypatch.setattr(entry.activity, "log", fail)
    with pytest.raises(RuntimeError, match="Log failure"):
        if operation == "cancel":
            entry.cancel_purchase(migrated_session, user, purchase_id)
        else:
            entry.edit_purchase(
                migrated_session,
                user,
                purchase_id,
                replace(
                    request,
                    items=[
                        replace(
                            request.items[0],
                            prices=replace(request.items[0].prices, mrp=D("99")),
                        )
                    ],
                ),
            )
    with Session(migrated_engine) as reader:
        saved = reader.get(Purchase, purchase_id)
        assert columns(saved) == before
        assert [columns(line) for line in saved.lines] == lines
        assert columns(reader.get(Product, product.id)) == prices
        assert len(list(reader.scalars(select(Batch)))) == 1
        assert len(list(reader.scalars(select(StockMovement)))) == 1
        assert reader.scalars(select(Counter)).one().last_number == 1
        assert check_stock(reader) == []
    assert logged() == logs


@pytest.mark.parametrize("change", ["date", "line_id", "duplicate_line", "total"])
def test_invalid_or_unagreed_edit_is_atomic(
    migrated_session, user, saved_purchase, logged, change
):
    purchase_id = saved_purchase.id
    request = entry.request_for_purchase(migrated_session, purchase_id)
    before, lines, logs = (
        columns(saved_purchase),
        [columns(line) for line in saved_purchase.lines],
        logged(),
    )
    if change == "date":
        request = replace(request, entry_date=dt.date(2027, 4, 1))
    elif change == "line_id":
        request = replace(request, items=[replace(request.items[0], line_id=999999)])
    elif change == "duplicate_line":
        request = replace(request, items=[request.items[0], request.items[0]])
    else:
        request = replace(request, supplier_invoice_total=D("500"))
    with pytest.raises(InvalidInput):
        entry.edit_purchase(migrated_session, user, purchase_id, request)
    assert columns(entry.purchase_for_id(migrated_session, purchase_id)) == before
    assert [columns(line) for line in saved_purchase.lines] == lines
    assert len(list(migrated_session.scalars(select(StockMovement)))) == 1
    assert logged() == logs
