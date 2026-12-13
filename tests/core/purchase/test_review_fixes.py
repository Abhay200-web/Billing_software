"""WP06-B1 review follow-ups alongside WP06-B2: invoices, expiry and prices."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from pharmacy.common.errors import ConfirmationNeeded, InvalidInput
from pharmacy.db.models.purchase import Purchase
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase import entry

D = Decimal


def test_duplicate_invoice_is_refused_without_stock_or_number_changes(
    migrated_session, user, purchase_request, product, logged
):
    entry.save_purchase(migrated_session, user, purchase_request)
    logs = logged()
    with pytest.raises(InvalidInput, match="already saved"):
        entry.save_purchase(
            migrated_session,
            user,
            replace(
                purchase_request,
                invoice_number=" INV-1 ",
                entry_date=dt.date(2027, 4, 1),
                invoice_date=dt.date(2026, 1, 1),
            ),
        )
    assert product.stock == 8
    assert len(list(migrated_session.scalars(select(Purchase)))) == 1
    assert len(list(migrated_session.scalars(select(Batch)))) == 1
    assert len(list(migrated_session.scalars(select(StockMovement)))) == 1
    assert [
        (row.financial_year, row.last_number)
        for row in migrated_session.scalars(select(Counter))
    ] == [(2026, 1)]
    assert logged() == logs


@pytest.mark.parametrize("difference", ["invoice_number", "supplier", "invoice_year"])
def test_invoice_identity_uses_supplier_number_and_calendar_invoice_year(
    migrated_session, user, purchase_request, difference
):
    entry.save_purchase(migrated_session, user, purchase_request)
    if difference == "invoice_number":
        request = replace(purchase_request, invoice_number="INV-2")
    elif difference == "supplier":
        supplier = create_supplier(
            migrated_session, user, "2", SupplierDetails("Other sample supplier")
        )
        request = replace(purchase_request, supplier_id=supplier.id)
    else:
        request = replace(purchase_request, invoice_date=dt.date(2027, 1, 1))
    assert entry.save_purchase(migrated_session, user, request).number == 2


def test_edit_cannot_collide_with_active_invoice_but_cancelled_invoice_is_available(
    migrated_session, user, purchase_request
):
    first = entry.save_purchase(migrated_session, user, purchase_request)
    second = entry.save_purchase(
        migrated_session, user, replace(purchase_request, invoice_number="INV-2")
    )
    request = replace(
        entry.request_for_purchase(migrated_session, second.id), invoice_number="inv-1"
    )
    with pytest.raises(InvalidInput, match="already saved"):
        entry.edit_purchase(migrated_session, user, second.id, request)
    assert second.invoice_number == "INV-2"
    entry.cancel_purchase(migrated_session, user, first.id)
    edited = entry.edit_purchase(migrated_session, user, second.id, request)
    assert edited.invoice_number == "INV-1"


def test_database_index_also_prevents_duplicate_active_invoice(
    migrated_session, user, purchase_request
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    fields = {
        column.key: getattr(saved, column.key)
        for column in saved.__table__.columns
        if column.key != "id"
    }
    fields["number"] = 2
    with pytest.raises(IntegrityError):
        migrated_session.execute(insert(Purchase).values(**fields))
    migrated_session.rollback()
    entry.cancel_purchase(migrated_session, user, saved.id)
    replacement = entry.save_purchase(migrated_session, user, purchase_request)
    assert replacement.number == 2


def test_free_only_zero_prices_leave_master_prices_unchanged(
    migrated_session, user, product, purchase_request, purchase_item
):
    paid = entry.save_purchase(migrated_session, user, purchase_request)
    free = replace(
        purchase_item,
        quantity=0,
        free_quantity=3,
        prices=ProductPrices(D("0"), D("0"), D("0"), D("0")),
    )
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            invoice_number="FREE-1",
            items=[free],
            supplier_invoice_total=D("0"),
        ),
    )
    assert (
        product.mrp,
        product.purchase_rate,
        product.sales_rate,
        product.ptr,
    ) == tuple(map(D, ["50", "33.35", "40", "45"]))
    assert saved.lines[0].mrp == D("0")
    assert product.stock == 11
    entry.cancel_purchase(migrated_session, user, paid.id)
    assert product.stock == 3
    assert product.mrp == D(
        "50"
    )  # the remaining free-only line cannot restore zero prices


@pytest.mark.parametrize("operation", ["save", "edit"])
def test_expired_stock_requires_confirmation_and_rolls_back_until_confirmed(
    migrated_session, user, product, purchase_request, purchase_item, logged, operation
):
    today = purchase_request.entry_date
    item = replace(purchase_item, expiry_date=today - dt.timedelta(days=1))
    if operation == "edit":
        saved = entry.save_purchase(
            migrated_session, user, purchase_request, today=today
        )
        request = entry.request_for_purchase(migrated_session, saved.id)
        request = replace(
            request, items=[replace(request.items[0], expiry_date=item.expiry_date)]
        )
        run = lambda **kw: entry.edit_purchase(
            migrated_session, user, saved.id, request, today=today, **kw
        )
        expected_stock, expected_documents = 8, 1
    else:
        request = replace(purchase_request, items=[item])
        run = lambda **kw: entry.save_purchase(
            migrated_session, user, request, today=today, **kw
        )
        expected_stock, expected_documents = 0, 0
    logs = logged()
    with pytest.raises(ConfirmationNeeded) as error:
        run()
    assert "Expired stock" in error.value.message
    assert product.stock == expected_stock
    assert len(list(migrated_session.scalars(select(Purchase)))) == expected_documents
    assert logged() == logs
    accepted = run(confirmed=True)
    assert accepted.number == 1
    assert accepted.lines[0].expiry_date == item.expiry_date
    assert product.stock == 8


def test_expiry_today_does_not_warn(
    migrated_session, user, purchase_request, purchase_item
):
    request = replace(
        purchase_request,
        items=[replace(purchase_item, expiry_date=purchase_request.entry_date)],
    )
    assert (
        entry.save_purchase(
            migrated_session, user, request, today=request.entry_date
        ).number
        == 1
    )


def test_entry_date_changes_within_year_retain_number_and_repost_dates(
    migrated_session, user, purchase_request
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    request = entry.request_for_purchase(migrated_session, saved.id)
    revised = replace(request, entry_date=dt.date(2027, 3, 31))
    entry.edit_purchase(migrated_session, user, saved.id, revised)
    assert (saved.financial_year, saved.number, saved.entry_date) == (
        2026,
        1,
        revised.entry_date,
    )
    movements = list(
        migrated_session.scalars(select(StockMovement).order_by(StockMovement.id))
    )
    assert [(row.change, row.moved_on) for row in movements] == [
        (8, request.entry_date),
        (-8, request.entry_date),
        (8, revised.entry_date),
    ]
