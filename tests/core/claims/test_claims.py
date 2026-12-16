"""WP10-B1: B25 claim workflow, saved snapshots and transactional controls."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import ExpiryClaim, ExpiryClaimLine
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.claims import claims
from pharmacy.services.claims.claims import ClaimItem, ClaimRequest
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import create_batch, edit_batch, lock_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.transfer import transfer_product

D = Decimal
DAY = dt.date(2026, 12, 16)
PRICES = ProductPrices(D(150), D(100), D(120), D(110))


@pytest.fixture
def batch(migrated_session, product):
    batch = create_batch(
        migrated_session,
        product,
        "OLD-BATCH",
        dt.date(2026, 1, 31),
        PRICES,
        dt.date(2025, 1, 1),
    )
    post(migrated_session, [Movement(batch, 5)], Reason.PURCHASE, "SAMPLE", DAY)
    migrated_session.commit()
    return batch


@pytest.fixture
def claim_request(batch):
    return ClaimRequest(DAY, batch.product.company_id, [ClaimItem(batch.id, 5)])


def test_entry_persists_saved_purchase_value_number_copy_and_activity(
    migrated_session, migrated_engine, user, batch, claim_request, logged
):
    history = list(migrated_session.scalars(select(StockMovement)))
    saved = claims.save_claim(migrated_session, user, claim_request)
    assert (saved.number, saved.financial_year, saved.total) == (1, 2026, D(500))
    assert saved.lines[0].rate == D(100)
    assert saved.lines[0].mrp == D(150)
    assert saved.lines[0].batch_id == batch.id
    assert saved.lines[0].product_id == batch.product_id
    with Session(migrated_engine) as reader:
        copy = claims.claim_print_data(reader, saved.id)
        assert copy.total == D(500)
        assert copy.company_name == batch.product.company.name
        assert copy.lines[0].batch_no == "OLD-BATCH"
        assert copy.lines[0].quantity == 5
        assert not copy.lines[0].is_adjusted
    assert batch.stock == batch.product.stock == 5
    assert list(migrated_session.scalars(select(StockMovement))) == history
    assert [row[2] for row in logged() if row[1] == "expiry_claim"] == [
        "Save expiry claim"
    ]


def test_preview_warnings_do_not_write_or_block_and_ignore_other_claims(
    migrated_session, migrated_engine, user, batch, claim_request
):
    statements = []

    def record(connection, cursor, statement, parameters, context, many):
        statements.append(statement.lstrip().split()[0].upper())

    event.listen(migrated_engine, "before_cursor_execute", record)
    try:
        preview = claims.preview_claim(migrated_session, claim_request)
    finally:
        event.remove(migrated_engine, "before_cursor_execute", record)
    assert preview.amounts.total == D(500)
    assert preview.warnings == ()
    assert not {"INSERT", "UPDATE", "DELETE"}.intersection(statements)
    claims.save_claim(migrated_session, user, claim_request)
    assert claims.preview_claim(migrated_session, claim_request).warnings == ()
    excess = replace(claim_request, items=[ClaimItem(batch.id, 6)])
    preview = claims.preview_claim(migrated_session, excess)
    assert preview.warnings == ("Claim quantity 6 exceeds stock 5 in batch OLD-BATCH.",)
    saved = claims.save_claim(migrated_session, user, excess)
    assert saved.total == D(600)
    assert batch.stock == 5


def test_multiple_lines_for_one_batch_warn_on_their_combined_quantity(
    migrated_session, user, batch, claim_request
):
    request = replace(
        claim_request, items=[ClaimItem(batch.id, 3), ClaimItem(batch.id, 3)]
    )
    assert len(claims.preview_claim(migrated_session, request).warnings) == 1
    assert claims.save_claim(migrated_session, user, request).total == D(600)


@pytest.mark.parametrize("expiry", [dt.date(2025, 1, 31), dt.date(2030, 1, 31)])
def test_any_batch_expiry_is_allowed(
    migrated_session, user, batch, claim_request, expiry
):
    edit_batch(migrated_session, user, batch.id, batch.batch_no, expiry, PRICES)
    assert (
        claims.save_claim(migrated_session, user, claim_request).lines[0].expiry_date
        == expiry
    )


def test_zero_stock_and_locked_batch_can_be_claimed_with_a_warning(
    migrated_session, user, batch, claim_request
):
    post(migrated_session, [Movement(batch, -5)], Reason.SALE, "SAMPLE", DAY)
    migrated_session.commit()
    lock_batch(migrated_session, user, batch.id, "Sample lock")
    assert claims.preview_claim(migrated_session, claim_request).warnings
    assert claims.save_claim(migrated_session, user, claim_request).total == D(500)
    assert batch.stock == 0


@pytest.mark.parametrize("quantity", [0, -1, True, 1.5, D(5), "5", 2**31])
def test_invalid_quantities_leave_documents_numbers_and_logs_unchanged(
    migrated_session, user, batch, claim_request, quantity
):
    before = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput, match="whole claim quantity"):
        claims.save_claim(
            migrated_session,
            user,
            replace(claim_request, items=[ClaimItem(batch.id, quantity)]),
        )
    assert list(migrated_session.scalars(select(ExpiryClaim))) == []
    assert list(migrated_session.scalars(select(ExpiryClaimLine))) == []
    assert migrated_session.get(Counter, ("claim", 2026)) is None
    assert list(migrated_session.scalars(select(ActivityLog))) == before
    assert batch.stock == 5


def test_empty_missing_or_foreign_inputs_are_refused(
    migrated_session, user, batch, claim_request
):
    with pytest.raises(InvalidInput, match="at least one"):
        claims.save_claim(migrated_session, user, replace(claim_request, items=[]))
    with pytest.raises(NotFound, match="batch"):
        claims.save_claim(
            migrated_session, user, replace(claim_request, items=[ClaimItem(-1, 1)])
        )
    with pytest.raises(NotFound, match="company"):
        claims.save_claim(migrated_session, user, replace(claim_request, company_id=-1))
    company = create_company(
        migrated_session, user, "13", CompanyDetails("Other sample", "OTHER")
    )
    with pytest.raises(InvalidInput, match="claim company"):
        claims.save_claim(
            migrated_session, user, replace(claim_request, company_id=company.id)
        )
    with pytest.raises(InvalidInput, match="batch purchase rate"):
        claims.save_claim(
            migrated_session,
            user,
            replace(claim_request, items=[ClaimItem(batch.id, 5, D(90))]),
        )


def test_adjustment_marks_whole_lines_without_changing_value_or_stock(
    migrated_session, user, batch, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    line = saved.lines[0]
    claims.set_adjusted(migrated_session, user, saved.id, {line.id: True})
    assert line.is_adjusted
    assert (line.quantity, line.rate, line.total, saved.total) == (
        5,
        D(100),
        D(500),
        D(500),
    )
    assert claims.claim_print_data(migrated_session, saved.id).lines[0].is_adjusted
    assert batch.stock == 5
    with pytest.raises(NotAllowed, match="adjusted lines"):
        claims.preview_edit(migrated_session, saved.id, [ClaimItem(batch.id, 3)])
    with pytest.raises(NotAllowed, match="adjusted lines"):
        claims.edit_claim(migrated_session, user, saved.id, [ClaimItem(batch.id, 3)])
    with pytest.raises(NotAllowed, match="adjusted lines"):
        claims.cancel_claim(migrated_session, user, saved.id)
    claims.set_adjusted(migrated_session, user, saved.id, {line.id: False})
    claims.edit_claim(migrated_session, user, saved.id, [ClaimItem(batch.id, 3, D(90))])
    assert saved.total == D(270)
    claims.cancel_claim(migrated_session, user, saved.id)
    assert saved.is_cancelled


def test_all_adjusted_lines_must_be_unmarked_before_edit_or_cancel(
    migrated_session, user, batch, claim_request
):
    saved = claims.save_claim(
        migrated_session,
        user,
        replace(claim_request, items=[ClaimItem(batch.id, 2), ClaimItem(batch.id, 3)]),
    )
    first, second = saved.lines
    claims.set_adjusted(
        migrated_session, user, saved.id, {first.id: True, second.id: True}
    )
    claims.set_adjusted(migrated_session, user, saved.id, {first.id: False})
    with pytest.raises(NotAllowed, match="adjusted lines"):
        claims.cancel_claim(migrated_session, user, saved.id)
    claims.set_adjusted(migrated_session, user, saved.id, {second.id: False})
    claims.cancel_claim(migrated_session, user, saved.id)
    assert saved.is_cancelled


def test_adjustment_validation_rolls_back_all_changes(
    migrated_session, user, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    line = saved.lines[0]
    for changes in ({line.id: True, -1: False}, {line.id: 1}, {}):
        with pytest.raises(InvalidInput):
            claims.set_adjusted(migrated_session, user, saved.id, changes)
        assert not line.is_adjusted


def test_edit_retains_number_and_snapshot_after_batch_edit(
    migrated_session, user, batch, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    copy = claims.claim_print_data(migrated_session, saved.id)
    request = claims.request_for_claim(migrated_session, saved.id)
    prices = ProductPrices(D(250), D(200), D(220), D(210))
    edit_batch(
        migrated_session, user, batch.id, "CHANGED", dt.date(2030, 1, 31), prices
    )
    assert claims.claim_print_data(migrated_session, saved.id) == copy
    item = replace(request.items[0], quantity=3, rate=None)
    assert claims.preview_edit(migrated_session, saved.id, [item]).amounts.total == D(
        300
    )
    claims.edit_claim(migrated_session, user, saved.id, [item])
    new_copy = claims.claim_print_data(migrated_session, saved.id)
    assert (new_copy.number, new_copy.financial_year, new_copy.claim_date) == (
        copy.number,
        copy.financial_year,
        copy.claim_date,
    )
    assert (
        new_copy.lines[0].batch_no,
        new_copy.lines[0].expiry_date,
        new_copy.lines[0].mrp,
    ) == ("OLD-BATCH", dt.date(2026, 1, 31), D(150))
    assert new_copy.lines[0].rate == D(100)
    assert new_copy.total == D(300)


def test_edits_add_and_remove_lines_and_reject_foreign_source_ids(
    migrated_session, user, batch, claim_request
):
    first = claims.save_claim(migrated_session, user, claim_request)
    second = claims.save_claim(migrated_session, user, claim_request)
    foreign = ClaimItem(batch.id, 1, line_id=second.lines[0].id)
    with pytest.raises(InvalidInput, match="original line"):
        claims.edit_claim(migrated_session, user, first.id, [foreign])
    original = claims.request_for_claim(migrated_session, first.id).items[0]
    with pytest.raises(InvalidInput, match="only once"):
        claims.edit_claim(migrated_session, user, first.id, [original, original])
    claims.edit_claim(
        migrated_session,
        user,
        first.id,
        [replace(original, quantity=2), ClaimItem(batch.id, 1, D(50))],
    )
    assert first.total == D(250)
    assert len(first.lines) == 2
    keep = claims.request_for_claim(migrated_session, first.id).items[1]
    claims.edit_claim(migrated_session, user, first.id, [keep])
    assert first.total == D(50)
    assert len(first.lines) == 1


def test_cancel_keeps_copy_and_number_and_blocks_further_changes(
    migrated_session, user, batch, claim_request
):
    first = claims.save_claim(migrated_session, user, claim_request)
    claims.cancel_claim(migrated_session, user, first.id)
    assert claims.claim_print_data(migrated_session, first.id).is_cancelled
    assert claims.claim_print_data(migrated_session, first.id).total == D(500)
    assert claims.search_claims(migrated_session) == []
    assert claims.search_claims(migrated_session, include_cancelled=True) == [first]
    for action in (
        lambda: claims.cancel_claim(migrated_session, user, first.id),
        lambda: claims.edit_claim(
            migrated_session, user, first.id, [ClaimItem(batch.id, 1)]
        ),
        lambda: claims.set_adjusted(
            migrated_session, user, first.id, {first.lines[0].id: True}
        ),
    ):
        with pytest.raises(NotAllowed, match="cancelled"):
            action()
    second = claims.save_claim(migrated_session, user, claim_request)
    next_year = claims.save_claim(
        migrated_session, user, replace(claim_request, claim_date=dt.date(2027, 4, 1))
    )
    assert (
        first.number,
        second.number,
        next_year.number,
        next_year.financial_year,
    ) == (1, 2, 1, 2027)
    assert batch.stock == 5


def test_search_filters_and_missing_claim(migrated_session, user, claim_request):
    saved = claims.save_claim(migrated_session, user, claim_request)
    assert claims.search_claims(
        migrated_session, company_id=claim_request.company_id, start=DAY, end=DAY
    ) == [saved]
    assert claims.search_claims(migrated_session, company_id=-1) == []
    assert (
        claims.search_claims(migrated_session, start=DAY + dt.timedelta(days=1)) == []
    )
    with pytest.raises(InvalidInput, match="start date"):
        claims.search_claims(
            migrated_session, start=DAY + dt.timedelta(days=1), end=DAY
        )
    for action in (
        claims.claim_for_id,
        claims.claim_print_data,
        claims.request_for_claim,
    ):
        with pytest.raises(NotFound, match="expiry claim"):
            action(migrated_session, -1)


@pytest.mark.parametrize("day", [None, "2026-12-16", dt.datetime(2026, 12, 16)])
def test_invalid_claim_dates(migrated_session, user, claim_request, day):
    with pytest.raises(InvalidInput):
        claims.save_claim(
            migrated_session, user, replace(claim_request, claim_date=day)
        )


@pytest.mark.parametrize("operation", ["save", "edit", "adjust", "cancel"])
def test_activity_failure_rolls_back_whole_operation(
    migrated_session, user, batch, claim_request, monkeypatch, operation
):
    saved = (
        None
        if operation == "save"
        else claims.save_claim(migrated_session, user, claim_request)
    )

    def fail(*args):
        migrated_session.flush()
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(claims.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        if operation == "save":
            claims.save_claim(migrated_session, user, claim_request)
        elif operation == "edit":
            claims.edit_claim(
                migrated_session, user, saved.id, [ClaimItem(batch.id, 2, D(80))]
            )
        elif operation == "adjust":
            claims.set_adjusted(
                migrated_session, user, saved.id, {saved.lines[0].id: True}
            )
        else:
            claims.cancel_claim(migrated_session, user, saved.id)
    if saved is None:
        assert claims.search_claims(migrated_session) == []
        assert migrated_session.get(Counter, ("claim", 2026)) is None
    else:
        saved = claims.claim_for_id(migrated_session, saved.id)
        assert saved.total == D(500)
        assert len(saved.lines) == 1
        assert saved.lines[0].quantity == 5
        assert not saved.lines[0].is_adjusted
        assert not saved.is_cancelled
    assert batch.stock == 5


def test_product_transfer_changes_code_without_changing_saved_claim(
    migrated_session, user, batch, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    company = create_company(
        migrated_session, user, "13", CompanyDetails("Other sample", "OTHER")
    )
    transfer = transfer_product(migrated_session, user, batch.product_id, company.id)
    copy = claims.claim_print_data(migrated_session, saved.id)
    assert copy.lines[0].product_code == transfer.new_code
    assert copy.total == D(500)
    assert copy.lines[0].batch_no == "OLD-BATCH"
    item = claims.request_for_claim(migrated_session, saved.id).items[0]
    claims.edit_claim(migrated_session, user, saved.id, [replace(item, quantity=3)])
    assert saved.total == D(300)


def test_stale_session_cannot_cancel_an_adjusted_claim(
    migrated_session, migrated_engine, user, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    with Session(migrated_engine) as stale:
        actor = stale.get(User, user.id)
        claims.claim_for_id(stale, saved.id)
        stale.commit()
        claims.set_adjusted(migrated_session, user, saved.id, {saved.lines[0].id: True})
        with pytest.raises(NotAllowed, match="adjusted lines"):
            claims.cancel_claim(stale, actor, saved.id)
    assert not claims.claim_for_id(migrated_session, saved.id).is_cancelled


def test_concurrent_claims_have_unique_numbers_without_consuming_stock(
    migrated_session, migrated_engine, user, batch, claim_request
):
    user_id = user.id
    barrier = Barrier(2)

    def attempt():
        with Session(migrated_engine) as writer:
            actor = writer.get(User, user_id)
            writer.commit()
            barrier.wait(timeout=10)
            return claims.save_claim(writer, actor, claim_request).number

    with ThreadPoolExecutor(max_workers=2) as pool:
        numbers = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(numbers) == [1, 2]
    assert migrated_session.get(Batch, batch.id, populate_existing=True).stock == 5


@pytest.mark.parametrize(
    "rate", [D(-1), D("1.001"), D("NaN"), D("Infinity"), D("9999999999.99"), 1.0]
)
def test_invalid_edit_prices_preserve_original_lines_and_total(
    migrated_session, user, batch, claim_request, rate
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    copy = claims.claim_print_data(migrated_session, saved.id)
    before = list(migrated_session.scalars(select(ActivityLog)))
    with pytest.raises(InvalidInput):
        claims.edit_claim(
            migrated_session, user, saved.id, [ClaimItem(batch.id, 5, rate)]
        )
    assert claims.claim_print_data(migrated_session, saved.id) == copy
    assert list(migrated_session.scalars(select(ActivityLog))) == before


def test_stale_edit_cannot_remove_an_adjusted_line(
    migrated_session, migrated_engine, user, batch, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    with Session(migrated_engine) as stale:
        actor = stale.get(User, user.id)
        claims.claim_for_id(stale, saved.id)
        stale.commit()
        claims.set_adjusted(migrated_session, user, saved.id, {saved.lines[0].id: True})
        with pytest.raises(NotAllowed, match="adjusted lines"):
            claims.edit_claim(stale, actor, saved.id, [ClaimItem(batch.id, 1)])
    assert claims.claim_for_id(migrated_session, saved.id).total == D(500)


def test_stale_session_cannot_cancel_twice(
    migrated_session, migrated_engine, user, claim_request
):
    saved = claims.save_claim(migrated_session, user, claim_request)
    with Session(migrated_engine) as stale:
        actor = stale.get(User, user.id)
        claims.claim_for_id(stale, saved.id)
        stale.commit()
        claims.cancel_claim(migrated_session, user, saved.id)
        with pytest.raises(NotAllowed, match="cancelled"):
            claims.cancel_claim(stale, actor, saved.id)
    logs = list(
        migrated_session.scalars(
            select(ActivityLog).where(ActivityLog.action == "Cancel expiry claim")
        )
    )
    assert len(logs) == 1
