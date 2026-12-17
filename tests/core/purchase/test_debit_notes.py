"""WP06-B5 supplier debit notes: B20 discount-only debt reduction."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.purchase import SupplierDebitNote, SupplierDebitNoteLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase import debit_notes, entry, payments
from pharmacy.services.purchase.debit_notes import (
    DebitNotePart,
    DebitNoteRequest,
    calculate_debit_note,
)
from pharmacy.services.purchase.supplier_outstanding import (
    amount_owed,
    purchase_dues,
    supplier_outstanding,
)

D = Decimal
DAY = dt.date(2026, 12, 15)


@pytest.fixture
def purchase(migrated_session, user, purchase_request):
    return entry.save_purchase(migrated_session, user, purchase_request)


@pytest.fixture
def note_request(purchase):
    return DebitNoteRequest(
        DAY,
        purchase.supplier_id,
        D(1000),
        D(100),
        [DebitNotePart(purchase.id, D(100))],
        " discount ",
    )


@pytest.mark.parametrize(
    ("full", "discount", "final"),
    [("1000", "100", "900"), ("1.01", "0.01", "1.00"), ("100", "100", "0")],
)
def test_only_discount_reduces_supplier_debt(full, discount, final):
    result = calculate_debit_note(Decimal(full), Decimal(discount))
    assert result.full_amount == Decimal(full)
    assert result.discount == result.debt_reduction == Decimal(discount)
    assert result.final_amount == Decimal(final)


@pytest.mark.parametrize(
    ("full", "discount"),
    [
        (Decimal(100), Decimal(101)),
        (Decimal(-1), Decimal(0)),
        (Decimal(100), Decimal(-1)),
        (Decimal("1.001"), Decimal(0)),
        (Decimal(100), Decimal("0.001")),
        (Decimal(10000000000), Decimal(0)),
        (Decimal("NaN"), Decimal(0)),
        (Decimal(100), Decimal("Infinity")),
        (100.0, Decimal(0)),
        (Decimal(100), True),
    ],
)
def test_invalid_amounts_are_rejected(full, discount):
    with pytest.raises(InvalidInput):
        calculate_debit_note(full, discount)


def test_note_reduces_debt_by_100_not_900_and_cancel_restores_it(
    migrated_session, user, purchase, note_request, logged
):
    stock = [(row.id, row.stock) for row in migrated_session.scalars(select(Batch))]
    history = list(migrated_session.scalars(select(StockMovement)))
    saved = debit_notes.save_debit_note(migrated_session, user, note_request)
    assert (saved.full_amount, saved.discount, saved.final_amount) == (
        D(1000),
        D(100),
        D(900),
    )
    assert saved.description == "DISCOUNT"
    assert saved.supplier_name == purchase.supplier_name
    assert amount_owed(migrated_session, purchase.supplier_id) == D(133)
    assert purchase_dues(migrated_session)[0].debited == D(100)
    assert supplier_outstanding(migrated_session)[0].owed == D(133)
    assert debit_notes.debit_note_for_id(migrated_session, saved.id) is saved
    debit_notes.cancel_debit_note(migrated_session, user, saved.id)
    assert amount_owed(migrated_session, purchase.supplier_id) == D(233)
    assert [
        (row.id, row.stock) for row in migrated_session.scalars(select(Batch))
    ] == stock
    assert list(migrated_session.scalars(select(StockMovement))) == history
    assert saved.lines[0].amount == D(100)
    assert [row[2] for row in logged() if row[1] == "supplier_debit_notes"] == [
        "Save supplier debit note",
        "Cancel supplier debit note",
    ]
    with pytest.raises(NotAllowed, match="already cancelled"):
        debit_notes.cancel_debit_note(migrated_session, user, saved.id)


def test_split_discount_and_search(
    migrated_session, user, purchase, purchase_request, note_request
):
    second = entry.save_purchase(
        migrated_session, user, replace(purchase_request, invoice_number="SECOND")
    )
    request = replace(
        note_request,
        parts=[DebitNotePart(purchase.id, D(60)), DebitNotePart(second.id, D(40))],
    )
    saved = debit_notes.save_debit_note(migrated_session, user, request)
    assert [row.due for row in purchase_dues(migrated_session)] == [D(173), D(193)]
    assert debit_notes.search_debit_notes(
        migrated_session, supplier_id=purchase.supplier_id
    ) == [saved]
    assert debit_notes.search_debit_notes(migrated_session, supplier_id=99999) == []
    debit_notes.cancel_debit_note(migrated_session, user, saved.id)
    assert debit_notes.search_debit_notes(migrated_session) == []
    assert debit_notes.search_debit_notes(migrated_session, include_cancelled=True) == [
        saved
    ]


@pytest.mark.parametrize(
    "parts",
    [
        [],
        [(0, "99")],
        [(0, "101")],
        [(0, "50"), (0, "50")],
        [(99999, "100")],
        [(0, "0")],
        [(0, "-1")],
        [(0, "0.001")],
    ],
)
def test_bad_allocations_leave_balances_counters_and_logs_unchanged(
    migrated_session, user, purchase, note_request, parts
):
    request = replace(
        note_request,
        parts=[
            DebitNotePart(purchase.id if key == 0 else key, D(value))
            for key, value in parts
        ],
    )
    logs = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput):
        debit_notes.save_debit_note(migrated_session, user, request)
    assert amount_owed(migrated_session, purchase.supplier_id) == D(233)
    assert list(migrated_session.scalars(select(SupplierDebitNote))) == []
    assert list(migrated_session.scalars(select(SupplierDebitNoteLine))) == []
    assert migrated_session.get(Counter, ("supplier_debit_note", 2026)) is None
    assert list(migrated_session.scalars(select(ActivityLog))) == logs


def test_refuses_allocations_above_due_and_payment_observes_note(
    migrated_session, user, purchase, note_request
):
    debit_notes.save_debit_note(migrated_session, user, note_request)
    request = replace(
        note_request, discount=D(134), parts=[DebitNotePart(purchase.id, D(134))]
    )
    with pytest.raises(InvalidInput, match="only Rs 133"):
        debit_notes.save_debit_note(migrated_session, user, request)
    with pytest.raises(InvalidInput, match="more than the supplier"):
        payments.save_payment(
            migrated_session,
            user,
            payments.PaymentRequest(
                DAY,
                purchase.supplier_id,
                D(134),
                [payments.PaymentPart(purchase.id, D(134))],
            ),
        )
    payments.save_payment(
        migrated_session,
        user,
        payments.PaymentRequest(
            DAY,
            purchase.supplier_id,
            D(133),
            [payments.PaymentPart(purchase.id, D(133))],
        ),
    )
    assert amount_owed(migrated_session, purchase.supplier_id) == D(0)


def test_foreign_supplier_and_cancelled_purchase_are_refused(
    migrated_session, user, purchase, note_request
):
    other = create_supplier(
        migrated_session, user, "2", SupplierDetails("Other supplier")
    )
    with pytest.raises(InvalidInput, match="belonging to this supplier"):
        debit_notes.save_debit_note(
            migrated_session, user, replace(note_request, supplier_id=other.id)
        )
    entry.cancel_purchase(migrated_session, user, purchase.id)
    with pytest.raises(InvalidInput, match="active purchase"):
        debit_notes.save_debit_note(migrated_session, user, note_request)


def test_active_note_blocks_purchase_changes_until_cancelled(
    migrated_session, user, purchase, note_request
):
    request = entry.request_for_purchase(migrated_session, purchase.id)
    saved = debit_notes.save_debit_note(migrated_session, user, note_request)
    with pytest.raises(NotAllowed, match="active supplier debit notes"):
        entry.edit_purchase(migrated_session, user, purchase.id, request)
    with pytest.raises(NotAllowed, match="active supplier debit notes"):
        entry.cancel_purchase(migrated_session, user, purchase.id)
    debit_notes.cancel_debit_note(migrated_session, user, saved.id)
    entry.edit_purchase(migrated_session, user, purchase.id, request)
    entry.cancel_purchase(migrated_session, user, purchase.id)


@pytest.mark.parametrize("operation", ["save", "cancel"])
def test_log_failure_rolls_back_note_and_number(
    migrated_session, user, note_request, monkeypatch, operation
):
    saved = (
        debit_notes.save_debit_note(migrated_session, user, note_request)
        if operation == "cancel"
        else None
    )
    before = amount_owed(migrated_session, note_request.supplier_id)

    def fail(*args):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(debit_notes.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        if saved:
            debit_notes.cancel_debit_note(migrated_session, user, saved.id)
        else:
            debit_notes.save_debit_note(migrated_session, user, note_request)
    assert amount_owed(migrated_session, note_request.supplier_id) == before
    if saved:
        assert not saved.is_cancelled
    else:
        assert migrated_session.get(Counter, ("supplier_debit_note", 2026)) is None
        assert list(migrated_session.scalars(select(SupplierDebitNote))) == []


def test_yearly_numbers_and_cancelled_number_not_reused(
    migrated_session, user, note_request
):
    first = debit_notes.save_debit_note(migrated_session, user, note_request)
    debit_notes.cancel_debit_note(migrated_session, user, first.id)
    second = debit_notes.save_debit_note(migrated_session, user, note_request)
    debit_notes.cancel_debit_note(migrated_session, user, second.id)
    third = debit_notes.save_debit_note(
        migrated_session, user, replace(note_request, note_date=dt.date(2027, 4, 1))
    )
    assert (first.number, second.number, third.number, third.financial_year) == (
        1,
        2,
        1,
        2027,
    )


@pytest.mark.parametrize("note_date", [None, "2026-12-15", dt.datetime(2026, 12, 15)])
def test_invalid_dates(migrated_session, user, note_request, note_date):
    with pytest.raises(InvalidInput):
        debit_notes.save_debit_note(
            migrated_session, user, replace(note_request, note_date=note_date)
        )


def test_missing_supplier_or_note(migrated_session, user, note_request):
    with pytest.raises(NotFound):
        debit_notes.save_debit_note(
            migrated_session, user, replace(note_request, supplier_id=99999)
        )
    with pytest.raises(NotFound):
        debit_notes.debit_note_for_id(migrated_session, 99999)
    with pytest.raises(NotFound):
        debit_notes.cancel_debit_note(migrated_session, user, 99999)


def test_concurrent_notes_cannot_exceed_unpaid_purchase(
    migrated_session, migrated_engine, user, note_request
):
    user_id = user.id
    request = replace(
        note_request,
        discount=D(200),
        parts=[DebitNotePart(note_request.parts[0].purchase_id, D(200))],
    )
    barrier = Barrier(2)

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            try:
                return debit_notes.save_debit_note(writer, actor, request).id
            except InvalidInput:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(result is not None for result in results) == 1
    assert amount_owed(migrated_session, request.supplier_id) == D(33)


def test_note_checks_balance_after_payment_and_return(
    migrated_session, user, purchase, note_request
):
    from pharmacy.services.purchase import returns

    payments.save_payment(
        migrated_session,
        user,
        payments.PaymentRequest(
            DAY,
            purchase.supplier_id,
            D(100),
            [payments.PaymentPart(purchase.id, D(100))],
        ),
    )
    returned = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            purchase.id, DAY, [returns.ReturnItem(purchase.lines[0].id, 2)]
        ),
    )
    due = D(133) - returned.net
    with pytest.raises(InvalidInput, match="only Rs"):
        debit_notes.save_debit_note(migrated_session, user, note_request)
    saved = debit_notes.save_debit_note(
        migrated_session,
        user,
        replace(
            note_request,
            discount=due,
            parts=[DebitNotePart(purchase.id, due)],
        ),
    )
    assert saved.discount == due
    assert amount_owed(migrated_session, purchase.supplier_id) == D(0)


def test_stale_session_cannot_cancel_twice(
    migrated_session, migrated_engine, user, note_request
):
    saved_id = debit_notes.save_debit_note(migrated_session, user, note_request).id
    user_id = user.id
    with Session(migrated_engine) as stale:
        debit_notes.debit_note_for_id(stale, saved_id)
        stale.commit()
        debit_notes.cancel_debit_note(migrated_session, user, saved_id)
        with pytest.raises(NotAllowed, match="already cancelled"):
            debit_notes.cancel_debit_note(stale, stale.get(User, user_id), saved_id)
    assert amount_owed(migrated_session, note_request.supplier_id) == D(233)
    assert (
        len(
            list(
                migrated_session.scalars(
                    select(ActivityLog).where(
                        ActivityLog.action == "Cancel supplier debit note"
                    )
                )
            )
        )
        == 1
    )


def test_zero_discount_does_not_reduce_debt(migrated_session, user, note_request):
    saved = debit_notes.save_debit_note(
        migrated_session, user, replace(note_request, discount=D(0), parts=[])
    )
    assert saved.final_amount == D(1000)
    assert saved.lines == []
    assert amount_owed(migrated_session, note_request.supplier_id) == D(233)


@pytest.mark.parametrize("note_date", [dt.date(2025, 5, 1), dt.date(2026, 12, 12)])
def test_note_before_purchase_is_rejected_without_saving_or_issuing_number(
    migrated_session, user, purchase, note_request, note_date
):
    logs = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput, match="before.*purchase"):
        debit_notes.save_debit_note(
            migrated_session, user, replace(note_request, note_date=note_date)
        )
    assert amount_owed(migrated_session, purchase.supplier_id) == D(233)
    assert list(migrated_session.scalars(select(SupplierDebitNote))) == []
    assert list(migrated_session.scalars(select(SupplierDebitNoteLine))) == []
    assert (
        migrated_session.get(Counter, ("supplier_debit_note", note_date.year)) is None
    )
    assert list(migrated_session.scalars(select(ActivityLog))) == logs


@pytest.mark.parametrize("days_after", [0, 1])
def test_note_on_or_after_purchase_date_is_accepted(
    migrated_session, user, purchase, note_request, days_after
):
    note_date = purchase.entry_date + dt.timedelta(days=days_after)
    saved = debit_notes.save_debit_note(
        migrated_session, user, replace(note_request, note_date=note_date)
    )
    assert saved.note_date == note_date
    assert amount_owed(migrated_session, purchase.supplier_id) == D(133)


def test_date_is_checked_against_every_allocated_purchase(
    migrated_session, user, purchase, purchase_request, note_request
):
    later = entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            entry_date=DAY + dt.timedelta(days=1),
            invoice_number="LATER",
        ),
    )
    request = replace(
        note_request,
        parts=[DebitNotePart(purchase.id, D(50)), DebitNotePart(later.id, D(50))],
    )
    logs = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput, match="before.*purchase"):
        debit_notes.save_debit_note(migrated_session, user, request)
    assert amount_owed(migrated_session, purchase.supplier_id) == D(466)
    assert list(migrated_session.scalars(select(SupplierDebitNote))) == []
    assert list(migrated_session.scalars(select(SupplierDebitNoteLine))) == []
    assert migrated_session.get(Counter, ("supplier_debit_note", 2026)) is None
    assert list(migrated_session.scalars(select(ActivityLog))) == logs


def test_empty_note_is_rejected_without_saving_or_issuing_number(
    migrated_session, user, supplier
):
    request = DebitNoteRequest(DAY, supplier.id, D(0), D(0), [])
    logs = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput, match="full amount.*greater than 0"):
        debit_notes.save_debit_note(migrated_session, user, request)
    assert amount_owed(migrated_session, supplier.id) == D(0)
    assert list(migrated_session.scalars(select(SupplierDebitNote))) == []
    assert list(migrated_session.scalars(select(SupplierDebitNoteLine))) == []
    assert migrated_session.get(Counter, ("supplier_debit_note", 2026)) is None
    assert list(migrated_session.scalars(select(ActivityLog))) == logs
