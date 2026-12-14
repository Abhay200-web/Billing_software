"""WP06-B5 payment entries: exact dues, selected purchases and safe reversal."""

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
from pharmacy.db.models.purchase import SupplierPayment, SupplierPaymentLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters.accounts import create_account, update_account
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase import entry, payments, returns
from pharmacy.services.purchase.payments import PaymentMode, PaymentPart, PaymentRequest
from pharmacy.services.purchase.supplier_outstanding import (
    amount_owed,
    purchase_dues,
    supplier_outstanding,
)
from pharmacy.services.stock.verification import check_stock

D = Decimal
DAY = dt.date(2026, 12, 14)


@pytest.fixture
def purchases(migrated_session, user, purchase_request):
    item = replace(
        purchase_request.items[0],
        quantity=50,
        free_quantity=0,
        discount_value=D(0),
        prices=entry.ProductPrices(D(150), D("95.24"), D(120), D(130)),
    )
    first = entry.save_purchase(
        migrated_session,
        user,
        replace(purchase_request, items=[item], supplier_invoice_total=D(5000)),
    )
    second = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            invoice_number="INV-2",
            items=[replace(item, quantity=30)],
            supplier_invoice_total=D(3000),
        ),
    )
    return first, second


@pytest.fixture
def payment_request(purchases):
    return PaymentRequest(
        DAY, purchases[0].supplier_id, D(2000), [PaymentPart(purchases[0].id, D(2000))]
    )


@pytest.fixture
def bank(migrated_session, user):
    return create_account(migrated_session, user, "BANK1", "Example bank")


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


def test_8000_debt_payment_2000_cancel_restores_8000_without_stock_changes(
    migrated_session, migrated_engine, user, purchases, payment_request, product, logged
):
    supplier_id = payment_request.supplier_id
    assert amount_owed(migrated_session, supplier_id) == D("8000.00")
    stock_before = [
        columns(row)
        for row in migrated_session.scalars(select(Batch).order_by(Batch.id))
    ]
    history_before = [
        columns(row)
        for row in migrated_session.scalars(
            select(StockMovement).order_by(StockMovement.id)
        )
    ]
    prices_before = columns(product)
    saved = payments.save_payment(migrated_session, user, payment_request)
    saved_id = saved.id
    assert amount_owed(migrated_session, supplier_id) == D("6000.00")
    assert [row.due for row in purchase_dues(migrated_session, supplier_id)] == [
        D(3000),
        D(3000),
    ]
    before = columns(saved)
    allocations = [columns(line) for line in saved.lines]
    payments.cancel_payment(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        read = payments.payment_for_id(reader, saved_id)
        assert columns(read) == before | {"is_cancelled": True}
        assert [columns(line) for line in read.lines] == allocations
        assert amount_owed(reader, supplier_id) == D("8000.00")
        assert [
            columns(row) for row in reader.scalars(select(Batch).order_by(Batch.id))
        ] == stock_before
        assert [
            columns(row)
            for row in reader.scalars(select(StockMovement).order_by(StockMovement.id))
        ] == history_before
        assert columns(reader.get(Product, product.id)) == prices_before
        assert check_stock(reader) == []
    assert [row[2] for row in logged() if row[1] == "supplier_payments"] == [
        "Save supplier payment",
        "Cancel supplier payment",
    ]


def test_user_can_choose_newer_purchase_and_split_payment(
    migrated_session, user, purchases, payment_request
):
    first, second = purchases
    saved = payments.save_payment(
        migrated_session,
        user,
        replace(payment_request, parts=[PaymentPart(second.id, D(2000))]),
    )
    assert saved.lines[0].purchase_id == second.id
    assert [row.due for row in purchase_dues(migrated_session)] == [D(5000), D(1000)]
    payments.save_payment(
        migrated_session,
        user,
        replace(
            payment_request,
            parts=[PaymentPart(first.id, D(1500)), PaymentPart(second.id, D(500))],
        ),
    )
    assert [row.due for row in purchase_dues(migrated_session)] == [D(3500), D(500)]


@pytest.mark.parametrize(
    "amount", [D(0), D(-1), D("1.001"), D("NaN"), D("Infinity"), 1.5, True]
)
def test_invalid_payment_amounts_save_nothing(
    migrated_session, user, payment_request, amount
):
    with pytest.raises(InvalidInput):
        payments.save_payment(
            migrated_session, user, replace(payment_request, amount=amount)
        )
    assert migrated_session.scalars(select(SupplierPayment)).all() == []
    assert migrated_session.get(Counter, ("payment", 2026)) is None


@pytest.mark.parametrize("amount", [D(0), D(-1), D("1.001")])
def test_invalid_allocation_amounts_are_refused(
    migrated_session, user, payment_request, amount
):
    with pytest.raises(InvalidInput):
        payments.save_payment(
            migrated_session,
            user,
            replace(
                payment_request,
                parts=[PaymentPart(payment_request.parts[0].purchase_id, amount)],
            ),
        )


def test_overpayments_mismatched_parts_duplicates_and_empty_selection_are_refused(
    migrated_session, user, purchases, payment_request
):
    first = purchases[0]
    invalid = [
        replace(
            payment_request, amount=D(6000), parts=[PaymentPart(first.id, D(6000))]
        ),
        replace(
            payment_request,
            amount=D("8000.01"),
            parts=[PaymentPart(first.id, D("8000.01"))],
        ),
        replace(payment_request, parts=[PaymentPart(first.id, D(1000))]),
        replace(
            payment_request,
            parts=[PaymentPart(first.id, D(1000)), PaymentPart(first.id, D(1000))],
        ),
        replace(payment_request, parts=[]),
        replace(payment_request, parts=[PaymentPart(99999, D(2000))]),
    ]
    for request in invalid:
        with pytest.raises(InvalidInput):
            payments.save_payment(migrated_session, user, request)
    assert amount_owed(migrated_session, payment_request.supplier_id) == D(8000)
    assert migrated_session.get(Counter, ("payment", 2026)) is None


def test_wrong_supplier_and_cancelled_purchases_cannot_be_paid(
    migrated_session, user, purchases, payment_request, purchase_request
):
    other = create_supplier(
        migrated_session, user, "2", SupplierDetails("Other supplier")
    )
    other_purchase = entry.save_purchase(
        migrated_session, user, replace(purchase_request, supplier_id=other.id)
    )
    with pytest.raises(InvalidInput):
        payments.save_payment(
            migrated_session,
            user,
            replace(payment_request, parts=[PaymentPart(other_purchase.id, D(2000))]),
        )
    entry.cancel_purchase(migrated_session, user, purchases[0].id)
    with pytest.raises(InvalidInput):
        payments.save_payment(migrated_session, user, payment_request)
    assert amount_owed(migrated_session, payment_request.supplier_id) == D(3000)


@pytest.mark.parametrize("mode", [PaymentMode.CHEQUE, PaymentMode.DD])
def test_cheque_and_dd_require_details_and_preserve_bank_snapshot(
    migrated_session, migrated_engine, user, payment_request, bank, mode
):
    for fields in (
        {},
        {"cheque_number": "CH123"},
        {"cheque_number": "CH123", "cheque_date": DAY},
    ):
        with pytest.raises(InvalidInput):
            payments.save_payment(
                migrated_session, user, replace(payment_request, mode=mode, **fields)
            )
    request = replace(
        payment_request,
        mode=mode,
        cheque_number=" ch123 ",
        cheque_date=DAY,
        account_id=bank.id,
    )
    saved_id = payments.save_payment(migrated_session, user, request).id
    original_bank_name = bank.name
    update_account(migrated_session, user, bank.id, "Renamed bank")
    with Session(migrated_engine) as reader:
        saved = payments.payment_for_id(reader, saved_id)
        assert (
            saved.mode,
            saved.cheque_number,
            saved.cheque_date,
            saved.account_id,
            saved.bank_name,
        ) == (mode.value, "CH123", DAY, bank.id, original_bank_name)


def test_cash_cannot_have_cheque_or_bank_details(
    migrated_session, user, payment_request, bank
):
    for fields in (
        {"cheque_number": "123"},
        {"cheque_date": DAY},
        {"account_id": bank.id},
    ):
        with pytest.raises(InvalidInput):
            payments.save_payment(
                migrated_session, user, replace(payment_request, **fields)
            )


@pytest.mark.parametrize("bad_date", [None, "2026-12-14", dt.datetime(2026, 12, 14)])
def test_invalid_dates_are_plain_errors(
    migrated_session, user, payment_request, bad_date
):
    with pytest.raises(InvalidInput):
        payments.save_payment(
            migrated_session, user, replace(payment_request, payment_date=bad_date)
        )
    with pytest.raises(InvalidInput):
        payments.save_payment(
            migrated_session,
            user,
            replace(
                payment_request,
                mode=PaymentMode.CHEQUE,
                cheque_number="123",
                cheque_date=bad_date,
                account_id=999,
            ),
        )


def test_unknown_mode_supplier_bank_and_payment_raise_plain_errors(
    migrated_session, user, payment_request
):
    for mode in (None, "transfer"):
        with pytest.raises(InvalidInput):
            payments.save_payment(
                migrated_session, user, replace(payment_request, mode=mode)
            )
    with pytest.raises(NotFound):
        payments.save_payment(
            migrated_session, user, replace(payment_request, supplier_id=999)
        )
    with pytest.raises(NotFound):
        payments.save_payment(
            migrated_session,
            user,
            replace(
                payment_request,
                mode=PaymentMode.CHEQUE,
                cheque_number="123",
                cheque_date=DAY,
                account_id=999,
            ),
        )
    with pytest.raises(NotFound):
        payments.payment_for_id(migrated_session, 999)
    with pytest.raises(NotFound):
        payments.cancel_payment(migrated_session, user, 999)


def test_cancelled_numbers_stay_issued_and_series_restarts_in_april(
    migrated_session, user, payment_request
):
    first = payments.save_payment(migrated_session, user, payment_request)
    payments.cancel_payment(migrated_session, user, first.id)
    second = payments.save_payment(migrated_session, user, payment_request)
    april = payments.save_payment(
        migrated_session,
        user,
        replace(
            payment_request,
            payment_date=dt.date(2027, 4, 1),
            amount=D(1000),
            parts=[PaymentPart(payment_request.parts[0].purchase_id, D(1000))],
        ),
    )
    assert (second.financial_year, second.number) == (2026, 2)
    assert (april.financial_year, april.number) == (2027, 1)


def test_search_and_outstanding_leave_out_cancelled_payments(
    migrated_session, user, payment_request
):
    first = payments.save_payment(migrated_session, user, payment_request)
    payments.cancel_payment(migrated_session, user, first.id)
    second = payments.save_payment(migrated_session, user, payment_request)
    assert payments.search_payments(migrated_session) == [second]
    assert payments.search_payments(migrated_session, include_cancelled=True) == [
        first,
        second,
    ]
    assert payments.search_payments(migrated_session, supplier_id=999) == []
    assert [row.owed for row in supplier_outstanding(migrated_session)] == [D(6000)]


def test_active_payment_blocks_purchase_changes_until_cancelled(
    migrated_session, user, purchases, payment_request
):
    purchase = purchases[0]
    request = entry.request_for_purchase(migrated_session, purchase.id)
    saved = payments.save_payment(migrated_session, user, payment_request)
    with pytest.raises(NotAllowed, match="supplier payments"):
        entry.edit_purchase(migrated_session, user, purchase.id, request)
    with pytest.raises(NotAllowed, match="supplier payments"):
        entry.cancel_purchase(migrated_session, user, purchase.id)
    payments.cancel_payment(migrated_session, user, saved.id)
    entry.edit_purchase(migrated_session, user, purchase.id, request)
    entry.cancel_purchase(migrated_session, user, purchase.id)
    assert amount_owed(migrated_session, payment_request.supplier_id) == D(3000)


def test_returns_reduce_dues_and_cancellation_restores_them(
    migrated_session, user, purchases, payment_request
):
    payments.save_payment(migrated_session, user, payment_request)
    request = returns.ReturnRequest(
        purchases[0].id, DAY, [returns.ReturnItem(purchases[0].lines[0].id, 5)]
    )
    saved = returns.save_return(migrated_session, user, request)
    assert saved.net == D("476.20")
    assert amount_owed(migrated_session, payment_request.supplier_id) == D("5523.80")
    returns.cancel_return(migrated_session, user, saved.id)
    assert amount_owed(migrated_session, payment_request.supplier_id) == D(6000)


@pytest.mark.parametrize("operation", ["save", "cancel"])
def test_logging_failure_rolls_back_document_allocations_and_counter(
    migrated_session, migrated_engine, user, payment_request, monkeypatch, operation
):
    saved_id = (
        payments.save_payment(migrated_session, user, payment_request).id
        if operation == "cancel"
        else None
    )
    before = amount_owed(migrated_session, payment_request.supplier_id)

    def fail(*args, **kwargs):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(payments.activity, "log", fail)
    with pytest.raises(RuntimeError):
        if operation == "save":
            payments.save_payment(migrated_session, user, payment_request)
        else:
            payments.cancel_payment(migrated_session, user, saved_id)
    with Session(migrated_engine) as reader:
        assert amount_owed(reader, payment_request.supplier_id) == before
        if saved_id is None:
            assert reader.scalars(select(SupplierPayment)).all() == []
            assert reader.scalars(select(SupplierPaymentLine)).all() == []
            assert reader.get(Counter, ("payment", 2026)) is None
        else:
            assert not reader.get(SupplierPayment, saved_id).is_cancelled
            assert reader.get(Counter, ("payment", 2026)).last_number == 1


@pytest.mark.parametrize("operation", ["save", "cancel"])
def test_concurrent_operations_cannot_overpay_or_cancel_twice(
    migrated_session, migrated_engine, user, payment_request, operation
):
    saved_id = (
        payments.save_payment(migrated_session, user, payment_request).id
        if operation == "cancel"
        else None
    )
    user_id = user.id
    barrier = Barrier(2)
    request = replace(
        payment_request,
        amount=D(4000),
        parts=[PaymentPart(payment_request.parts[0].purchase_id, D(4000))],
    )

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            try:
                if operation == "save":
                    payments.save_payment(writer, actor, request)
                else:
                    payments.cancel_payment(writer, actor, saved_id)
                return True
            except (InvalidInput, NotAllowed):
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    with Session(migrated_engine) as reader:
        assert amount_owed(reader, request.supplier_id) == (
            D(4000) if operation == "save" else D(8000)
        )
        assert check_stock(reader) == []
        if operation == "cancel":
            logs = list(
                reader.scalars(
                    select(ActivityLog).where(
                        ActivityLog.action == "Cancel supplier payment"
                    )
                )
            )
            assert len(logs) == 1
