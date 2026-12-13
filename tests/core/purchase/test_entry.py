"""WP06-B1: real migrations, snapshots, stock, numbering and atomic rollback."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.masters import Product, Tax
from pharmacy.db.models.purchase import Purchase, PurchaseLine
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters import products, suppliers, taxes
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.numbering import CounterName
from pharmacy.services.purchase import entry
from pharmacy.services.purchase.calculator import DiscountKind, TaxMode
from pharmacy.services.stock.batches import edit_batch
from pharmacy.services.stock.transfer import transfer_product
from pharmacy.services.stock.verification import check_stock

D = Decimal


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


def test_save_persists_header_lines_prices_stock_and_log(
    migrated_session, migrated_engine, user, product, supplier, purchase_request, logged
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    saved_id = saved.id
    with Session(migrated_engine) as reader:
        purchase = entry.purchase_for_id(reader, saved_id)
        assert (purchase.number, purchase.financial_year, purchase.invoice_number) == (
            1,
            2026,
            "INV-1",
        )
        assert (purchase.supplier_name, purchase.supplier_gstin) == (
            supplier.name,
            supplier.gstin,
        )
        assert (purchase.taxable, purchase.cgst, purchase.sgst, purchase.igst) == tuple(
            map(D, ["221.78", "5.54", "5.54", "0"])
        )
        assert (
            purchase.calculated_total,
            purchase.supplier_invoice_total,
            purchase.rounding,
            purchase.net,
        ) == tuple(map(D, ["232.86", "233", "0.14", "233"]))
        line = purchase.lines[0]
        assert (
            line.line_no,
            line.product_id,
            line.batch_no,
            line.quantity,
            line.free_quantity,
        ) == (1, product.id, "LOT-A", 7, 1)
        assert (line.cgst_percent, line.sgst_percent, line.igst_percent) == (
            D("2.5"),
            D("2.5"),
            D("5"),
        )
        assert all(
            (
                line.mrp_changed,
                line.purchase_rate_changed,
                line.sales_rate_changed,
                line.ptr_changed,
            )
        )
        assert (line.batch.stock, line.product.stock) == (8, 8)
        assert (
            line.product.mrp,
            line.product.purchase_rate,
            line.product.sales_rate,
            line.product.ptr,
        ) == tuple(map(D, ["50", "33.35", "40", "45"]))
        movement = reader.scalars(select(StockMovement)).one()
        assert (
            movement.batch_id,
            movement.change,
            movement.reason,
            movement.reference,
            movement.moved_on,
        ) == (line.batch_id, 8, "Purchase", "2026/1", purchase.entry_date)
        assert check_stock(reader) == []
    assert logged()[-1][1:3] == ("purchase", "Save purchase")


def test_preview_has_no_document_number_stock_price_or_log_side_effects(
    migrated_session, user, product, purchase_request, logged
):
    before, logs = columns(product), logged()
    result = entry.preview_purchase(migrated_session, purchase_request)
    assert result.net == D("233")
    assert columns(product) == before
    for model in (Purchase, PurchaseLine, Batch, StockMovement, Counter):
        assert list(migrated_session.scalars(select(model))) == []
    assert logged() == logs


def test_repeated_batch_numbers_stay_separate_and_price_flags_compare_in_order(
    migrated_session, user, product, purchase_request, purchase_item
):
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[purchase_item, purchase_item],
            supplier_invoice_total=D("465.72"),
        ),
    )
    first, second = saved.lines
    assert first.batch_id != second.batch_id
    assert first.batch_no == second.batch_no == "LOT-A"
    assert first.purchase_rate_changed and second.purchase_rate_changed
    assert (first.batch.stock, second.batch.stock, product.stock) == (8, 8, 16)
    assert check_stock(migrated_session) == []


def test_multiple_products_post_and_roll_back_together(
    migrated_session,
    migrated_engine,
    user,
    product,
    company,
    details,
    purchase_request,
    purchase_item,
    monkeypatch,
):
    other = products.create_product(migrated_session, user, company.id, "6", details)
    request = replace(
        purchase_request,
        items=[purchase_item, replace(purchase_item, product_id=other.id)],
        supplier_invoice_total=D("465.72"),
    )
    entry.save_purchase(migrated_session, user, request)
    assert (product.stock, other.stock) == (8, 8)
    before = {row.id: columns(row) for row in (product, other)}
    real_post = entry.post

    def fail_after_post(*args, **kwargs):
        real_post(*args, **kwargs)
        raise RuntimeError("After both products")

    monkeypatch.setattr(entry, "post", fail_after_post)
    with pytest.raises(RuntimeError, match="After both products"):
        entry.save_purchase(
            migrated_session, user, replace(request, invoice_number="INV-2")
        )
    with Session(migrated_engine) as reader:
        assert {key: columns(reader.get(Product, key)) for key in before} == before
        assert len(list(reader.scalars(select(Purchase)))) == 1
        assert len(list(reader.scalars(select(Batch)))) == 2
        assert len(list(reader.scalars(select(StockMovement)))) == 2
        assert check_stock(reader) == []


@pytest.mark.parametrize(
    "gstin,expected",
    [
        ("", TaxMode.CGST_SGST),
        ("32" + "0" * 13, TaxMode.CGST_SGST),
        ("27" + "0" * 13, TaxMode.IGST),
    ],
)
def test_tax_mode_suggestion(supplier, gstin, expected):
    supplier.gstin = gstin
    assert entry.suggested_tax_mode(supplier) is expected


def test_explicit_igst_override_and_selected_tax_code_are_saved(
    migrated_session, user, product, purchase_request, purchase_item
):
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            tax_mode=TaxMode.IGST,
            items=[replace(purchase_item, tax_code=" gst18 ")],
            supplier_invoice_total=D("261.70"),
        ),
    )
    line = saved.lines[0]
    assert saved.tax_mode == "igst"
    assert (line.tax_code, line.cgst, line.sgst, line.igst) == (
        "GST18",
        D("0"),
        D("0"),
        D("39.92"),
    )
    assert product.tax.code == "GST5"


@pytest.mark.parametrize("mode,igst", [(None, "11.09"), (TaxMode.CGST_SGST, "0.00")])
def test_out_of_state_supplier_suggestion_can_be_overridden(
    migrated_session, user, supplier, purchase_request, mode, igst
):
    suppliers.update_supplier(
        migrated_session,
        user,
        supplier.id,
        suppliers.SupplierDetails("Sample supplier", gstin="27" + "0" * 13),
    )
    saved = entry.save_purchase(
        migrated_session, user, replace(purchase_request, tax_mode=mode)
    )
    assert saved.igst == D(igst)


def test_fixed_discount_other_charges_and_negative_adjustment_are_saved(
    migrated_session, user, purchase_request, purchase_item
):
    item = replace(
        purchase_item,
        quantity=1,
        discount_kind=DiscountKind.AMOUNT,
        discount_value=D("3.35"),
    )
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[item],
            other_charges=D("5.50"),
            supplier_invoice_total=D("36.50"),
        ),
    )
    assert (
        saved.taxable,
        saved.cgst,
        saved.sgst,
        saved.other_charges,
        saved.calculated_total,
        saved.rounding,
        saved.net,
    ) == tuple(map(D, ["30", "0.75", "0.75", "5.50", "37", "-0.50", "36.50"]))
    assert saved.lines[0].discount_kind == "amount"


def test_another_purchase_refreshes_preloaded_product_prices(
    migrated_session, migrated_engine, user, product, purchase_request
):
    assert product.purchase_rate == D("0")
    with Session(migrated_engine) as writer:
        entry.save_purchase(writer, writer.get(User, user.id), purchase_request)
    assert product.purchase_rate == D("0")  # deliberately stale identity-map value
    second = entry.save_purchase(
        migrated_session, user, replace(purchase_request, invoice_number="INV-2")
    )
    line = second.lines[0]
    assert not any(
        (
            line.mrp_changed,
            line.purchase_rate_changed,
            line.sales_rate_changed,
            line.ptr_changed,
        )
    )
    assert second.number == 2
    assert product.stock == 16


def test_prices_expiry_and_tax_snapshots_survive_batch_tax_and_product_changes(
    migrated_session, migrated_engine, user, product, purchase_request
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    saved_id, line_id = saved.id, saved.lines[0].id
    before, header = columns(saved.lines[0]), columns(saved)
    edit_batch(
        migrated_session,
        user,
        saved.lines[0].batch_id,
        "CHANGED",
        dt.date(2030, 1, 31),
        ProductPrices(D("80"), D("60"), D("70"), D("75")),
    )
    tax = migrated_session.scalars(select(Tax).where(Tax.code == "GST5")).one()
    taxes.update_tax(migrated_session, user, tax.id, "New rate", D("6"))
    target = create_company(
        migrated_session, user, "13", CompanyDetails("New company", "NEW")
    )
    transfer_product(migrated_session, user, product.id, target.id)
    with Session(migrated_engine) as reader:
        purchase = entry.purchase_for_id(reader, saved_id)
        line = reader.get(PurchaseLine, line_id)
        assert columns(line) == before
        assert columns(purchase) == header
        assert line.product.company_id == target.id
        assert line.product.code.startswith("013")
        assert line.batch.batch_no == "CHANGED"
        assert "company_id" not in line.__table__.columns
        assert "product_code" not in line.__table__.columns


def test_number_restarts_per_financial_year_and_is_separate_from_bills(
    migrated_session, user, purchase_request
):
    results = []
    for day in (dt.date(2026, 3, 31), dt.date(2026, 4, 1), dt.date(2027, 3, 31)):
        saved = entry.save_purchase(
            migrated_session,
            user,
            replace(purchase_request, entry_date=day, invoice_number=f"INV-{day}"),
        )
        results.append((saved.financial_year, saved.number))
    assert results == [(2025, 1), (2026, 1), (2026, 2)]
    assert {row.name for row in migrated_session.scalars(select(Counter))} == {
        CounterName.PURCHASE.value
    }


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"supplier_id": 999999}, NotFound),
        ({"invoice_number": " "}, InvalidInput),
        ({"invoice_number": "x" * 16}, InvalidInput),
        ({"invoice_date": "bad"}, InvalidInput),
        ({"entry_date": dt.datetime(2026, 12, 13)}, InvalidInput),
        ({"items": []}, InvalidInput),
        ({"tax_mode": "bad"}, InvalidInput),
        ({"supplier_invoice_total": D("233.87")}, InvalidInput),
        ({"other_charges": D("-1")}, InvalidInput),
    ],
)
def test_invalid_headers_save_nothing(
    migrated_session, user, product, purchase_request, logged, changes, error
):
    before, logs = columns(product), logged()
    with pytest.raises(error):
        entry.save_purchase(
            migrated_session, user, replace(purchase_request, **changes)
        )
    assert columns(product) == before
    for model in (Purchase, PurchaseLine, Batch, StockMovement, Counter):
        assert list(migrated_session.scalars(select(model))) == []
    assert logged() == logs


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"product_id": 999999}, NotFound),
        ({"tax_code": "bad"}, NotFound),
        ({"batch_no": ""}, InvalidInput),
        ({"expiry_date": None}, InvalidInput),
        ({"expiry_date": "12-30"}, InvalidInput),
        ({"quantity": -1}, InvalidInput),
        ({"quantity": True}, InvalidInput),
        ({"quantity": D("1.5")}, InvalidInput),
        ({"free_quantity": -1}, InvalidInput),
        ({"quantity": 0, "free_quantity": 0}, InvalidInput),
        ({"quantity": 2**63}, InvalidInput),
        ({"discount_value": D("101")}, InvalidInput),
    ],
)
def test_invalid_later_line_rolls_back_entire_purchase(
    migrated_session,
    user,
    product,
    purchase_request,
    purchase_item,
    logged,
    changes,
    error,
):
    before, logs = columns(product), logged()
    request = replace(
        purchase_request, items=[purchase_item, replace(purchase_item, **changes)]
    )
    with pytest.raises(error):
        entry.save_purchase(migrated_session, user, request)
    for model in (Purchase, PurchaseLine, Batch, StockMovement, Counter):
        assert list(migrated_session.scalars(select(model))) == []
    assert columns(product) == before
    assert logged() == logs


@pytest.mark.parametrize("phase", ["post", "prices", "log"])
def test_failure_rolls_back_document_stock_latest_prices_number_and_log(
    migrated_session,
    migrated_engine,
    user,
    product,
    purchase_request,
    purchase_item,
    logged,
    monkeypatch,
    phase,
):
    entry.save_purchase(migrated_session, user, purchase_request)
    before, logs = columns(product), logged()
    function = {"post": "post", "prices": "set_latest_prices", "log": "log"}[phase]
    target = entry.activity if phase == "log" else entry
    real = getattr(target, function)

    def fail(*args, **kwargs):
        real(*args, **kwargs)
        migrated_session.flush()
        raise RuntimeError("Purchase failure")

    revised = replace(
        purchase_request,
        invoice_number="INV-2",
        items=[
            replace(purchase_item, prices=replace(purchase_item.prices, mrp=D("70")))
        ],
    )
    with monkeypatch.context() as patch:
        patch.setattr(target, function, fail)
        with pytest.raises(RuntimeError, match="Purchase failure"):
            entry.save_purchase(migrated_session, user, revised)
    with Session(migrated_engine) as reader:
        assert columns(reader.get(Product, product.id)) == before
        assert len(list(reader.scalars(select(Purchase)))) == 1
        assert len(list(reader.scalars(select(Batch)))) == 1
        assert len(list(reader.scalars(select(StockMovement)))) == 1
        assert reader.scalars(select(Counter)).one().last_number == 1
        assert check_stock(reader) == []
    assert logged() == logs
    assert (
        entry.save_purchase(
            migrated_session, user, replace(purchase_request, invoice_number="INV-2")
        ).number
        == 2
    )


def test_free_only_line_and_no_expiry_product(
    migrated_session, user, product, details, purchase_request, purchase_item
):
    products.update_product(
        migrated_session, user, product.id, replace(details, no_expiry=True)
    )
    saved = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[
                replace(purchase_item, quantity=0, free_quantity=3, expiry_date=None)
            ],
            supplier_invoice_total=D("0"),
        ),
    )
    assert saved.lines[0].batch.stock == 3
    assert saved.lines[0].expiry_date is None
    assert saved.net == D("0")


def test_purchase_blocks_supplier_deletion_and_is_searchable(
    migrated_session, user, supplier, purchase_request
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    with pytest.raises(NotAllowed):
        suppliers.delete_supplier(migrated_session, user, supplier.id)
    assert entry.search_purchases(migrated_session, supplier.id) == [saved]
    assert entry.search_purchases(migrated_session, 999999) == []
    with pytest.raises(NotFound):
        entry.purchase_for_id(migrated_session, 999999)
