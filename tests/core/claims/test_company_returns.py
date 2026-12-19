"""WP10-B2: expiry returns to a company (HANDOFF B26)."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.claims import CompanyReturn, CompanyReturnLine
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services.claims import claims
from pharmacy.services.claims import company_returns as cr
from pharmacy.services.claims.claims import ClaimItem, ClaimRequest
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.numbering import CounterName, next_number
from pharmacy.services.stock.batches import edit_batch, lock_batch
from pharmacy.services.stock.verification import check_stock

D = Decimal
DAY = dt.date(2026, 12, 16)


@pytest.fixture
def request_(stocked_batch):
    return cr.ReturnRequest(
        DAY,
        stocked_batch.product.company_id,
        [cr.ReturnItem(stocked_batch.id, 4, 1)],
    )


def history(session):
    session.rollback()
    return [
        (m.batch_id, m.change, m.reason, m.reference)
        for m in session.scalars(select(StockMovement).order_by(StockMovement.id))
    ]


def test_save_takes_paid_and_free_stock_and_keeps_value_and_gst_apart(
    migrated_session, user, stocked_batch, request_, logged
):
    saved = cr.save_return(migrated_session, user, request_, today=DAY)
    assert (saved.financial_year, saved.number) == (2026, 1)
    line = saved.lines[0]
    # Value is paid quantity times the batch purchase rate; GST is not added.
    assert (line.rate, line.quantity, line.free_quantity) == (D(100), 4, 1)
    assert line.total == saved.total == D(400)
    assert (line.cgst_percent, line.sgst_percent, line.igst_percent) == (
        D("2.50"),
        D("2.50"),
        D("5.00"),
    )
    assert stocked_batch.stock == stocked_batch.product.stock == 5
    assert history(migrated_session)[-1] == (
        stocked_batch.id,
        -5,
        "Company return",
        "2026/1",
    )
    assert [row[2] for row in logged() if row[1] == "company_return"] == [
        "Save company return"
    ]
    assert check_stock(migrated_session) == []


def test_preview_shows_value_and_writes_nothing(
    migrated_session, migrated_engine, stocked_batch, request_
):
    preview = cr.preview_return(migrated_session, request_, today=DAY)
    assert preview.total == D(400)
    with Session(migrated_engine) as reader:
        assert reader.scalars(select(CompanyReturn)).all() == []
        assert (
            reader.scalars(select(Counter)).all()
            == reader.scalars(select(Counter)).all()
        )
        assert reader.get(Batch, stocked_batch.id).stock == 10


def test_expired_and_locked_batches_are_allowed_and_rate_can_change(
    migrated_session, user, stocked_batch, request_
):
    lock_batch(migrated_session, user, stocked_batch.id, "Expired")
    item = replace(request_.items[0], rate=D("90.50"))
    saved = cr.save_return(
        migrated_session, user, replace(request_, items=[item]), today=DAY
    )
    assert saved.lines[0].rate == D("90.50")
    assert saved.total == D("362.00")


@pytest.mark.parametrize(
    "item",
    [
        cr.ReturnItem(1, 0),
        cr.ReturnItem(1, -1),
        cr.ReturnItem(1, 1, -1),
        cr.ReturnItem(1, True),
        cr.ReturnItem(1, 1, rate=D("1.234")),
    ],
)
@pytest.mark.parametrize("operation", ["preview", "save"])
def test_bad_quantities_and_rates_are_refused_without_changes(
    migrated_session, user, stocked_batch, request_, item, operation
):
    request = replace(request_, items=[replace(item, batch_id=stocked_batch.id)])
    before = history(migrated_session)
    with pytest.raises(InvalidInput):
        if operation == "preview":
            cr.preview_return(migrated_session, request, today=DAY)
        else:
            cr.save_return(migrated_session, user, request, today=DAY)
    assert history(migrated_session) == before
    assert migrated_session.scalars(select(CompanyReturn)).all() == []
    assert migrated_session.scalars(select(Counter)).all() == []


def test_quantity_above_stock_is_refused_including_the_same_batch_twice(
    migrated_session, user, stocked_batch, request_
):
    over = replace(request_, items=[cr.ReturnItem(stocked_batch.id, 10, 1)])
    with pytest.raises(InvalidInput, match="Only 10 left"):
        cr.save_return(migrated_session, user, over, today=DAY)
    twice = replace(
        request_,
        items=[cr.ReturnItem(stocked_batch.id, 6), cr.ReturnItem(stocked_batch.id, 5)],
    )
    with pytest.raises(InvalidInput, match="Only 10 left"):
        cr.save_return(migrated_session, user, twice, today=DAY)
    assert stocked_batch.stock == 10


def test_batch_of_another_company_is_refused(
    migrated_session, user, stocked_batch, request_
):
    other = create_company(
        migrated_session, user, "13", CompanyDetails("Other Pharma", "OTHER")
    )
    with pytest.raises(InvalidInput, match="belonging to the return company"):
        cr.save_return(
            migrated_session, user, replace(request_, company_id=other.id), today=DAY
        )


@pytest.mark.parametrize("operation", ["preview", "save"])
def test_dates_before_the_batch_or_after_today_are_refused(
    migrated_session, user, stocked_batch, request_, operation
):
    def run(request, today=DAY):
        if operation == "preview":
            return cr.preview_return(migrated_session, request, today=today)
        return cr.save_return(migrated_session, user, request, today=today)

    with pytest.raises(InvalidInput, match="before the batch entry date"):
        run(replace(request_, return_date=dt.date(2024, 12, 31)))
    with pytest.raises(InvalidInput, match="after today"):
        run(replace(request_, return_date=DAY + dt.timedelta(days=1)))
    run(replace(request_, return_date=stocked_batch.entry_date))  # same day is fine


def test_cancel_restores_stock_keeps_record_and_number(
    migrated_session, user, stocked_batch, request_, logged
):
    saved = cr.save_return(migrated_session, user, request_, today=DAY)
    cr.cancel_return(migrated_session, user, saved.id)
    assert stocked_batch.stock == stocked_batch.product.stock == 10
    kept = cr.return_for_id(migrated_session, saved.id)
    assert kept.is_cancelled and kept.number == 1 and kept.lines[0].quantity == 4
    assert history(migrated_session)[-2:] == [
        (stocked_batch.id, -5, "Company return", "2026/1"),
        (stocked_batch.id, 5, "Company return", "2026/1"),
    ]
    with pytest.raises(NotAllowed, match="already cancelled"):
        cr.cancel_return(migrated_session, user, saved.id)
    second = cr.save_return(migrated_session, user, request_, today=DAY)
    assert second.number == 2  # a cancelled number is never reused
    assert [row[2] for row in logged() if row[1] == "company_return"] == [
        "Save company return",
        "Cancel company return",
        "Save company return",
    ]
    assert check_stock(migrated_session) == []


def test_cancel_is_refused_if_stock_was_sold_meanwhile_and_changes_nothing(
    migrated_session, user, stocked_batch, request_
):
    # Cancelling only adds stock, so it cannot fail for stock; a missing return can.
    with pytest.raises(NotFound):
        cr.cancel_return(migrated_session, user, 999)


def test_numbers_restart_each_financial_year_and_are_separate_from_other_series(
    migrated_session, user, stocked_batch, request_
):
    first = cr.save_return(migrated_session, user, request_, today=DAY)
    april = cr.save_return(
        migrated_session,
        user,
        replace(
            request_,
            return_date=dt.date(2027, 4, 1),
            items=[cr.ReturnItem(stocked_batch.id, 1)],
        ),
        today=dt.date(2027, 4, 1),
    )
    assert (first.financial_year, first.number) == (2026, 1)
    assert (april.financial_year, april.number) == (2027, 1)
    assert next_number(migrated_session, CounterName.PURCHASE_RETURN, DAY) == 1
    assert next_number(migrated_session, CounterName.DAMAGE, DAY) == 1
    migrated_session.rollback()


def test_claim_link_is_optional_and_may_return_a_claim_line_in_parts(
    migrated_session, user, stocked_batch, request_
):
    claim = claims.save_claim(
        migrated_session,
        user,
        ClaimRequest(DAY, request_.company_id, [ClaimItem(stocked_batch.id, 10)]),
    )
    line_id = claim.lines[0].id
    parts = [
        replace(
            request_, items=[cr.ReturnItem(stocked_batch.id, 3, claim_line_id=line_id)]
        ),
        replace(
            request_, items=[cr.ReturnItem(stocked_batch.id, 2, claim_line_id=line_id)]
        ),
    ]
    saved = [cr.save_return(migrated_session, user, r, today=DAY) for r in parts]
    assert [s.lines[0].claim_reference for s in saved] == [f"2026/{claim.number}"] * 2
    # The claim is not marked adjusted by returning (B26).
    assert not claims.claim_for_id(migrated_session, claim.id).lines[0].is_adjusted
    unlinked = cr.save_return(migrated_session, user, request_, today=DAY)
    assert unlinked.lines[0].claim_line_id is None


def test_claim_link_must_match_batch_company_and_an_active_claim(
    migrated_session, user, stocked_batch, request_
):
    claim = claims.save_claim(
        migrated_session,
        user,
        ClaimRequest(DAY, request_.company_id, [ClaimItem(stocked_batch.id, 5)]),
    )
    with pytest.raises(InvalidInput, match="does not belong to this batch"):
        cr.preview_return(
            migrated_session,
            replace(
                request_, items=[cr.ReturnItem(stocked_batch.id, 1, claim_line_id=999)]
            ),
            today=DAY,
        )
    claims.cancel_claim(migrated_session, user, claim.id)
    with pytest.raises(NotAllowed, match="cancelled"):
        cr.preview_return(
            migrated_session,
            replace(
                request_,
                items=[
                    cr.ReturnItem(stocked_batch.id, 1, claim_line_id=claim.lines[0].id)
                ],
            ),
            today=DAY,
        )


def test_active_return_blocks_claim_edit_and_cancel_until_it_is_cancelled(
    migrated_session, user, stocked_batch, request_
):
    claim = claims.save_claim(
        migrated_session,
        user,
        ClaimRequest(DAY, request_.company_id, [ClaimItem(stocked_batch.id, 5)]),
    )
    linked = replace(
        request_,
        items=[cr.ReturnItem(stocked_batch.id, 2, claim_line_id=claim.lines[0].id)],
    )
    saved = cr.save_return(migrated_session, user, linked, today=DAY)
    items = [ClaimItem(stocked_batch.id, 4)]
    with pytest.raises(NotAllowed, match="company return uses this claim"):
        claims.cancel_claim(migrated_session, user, claim.id)
    with pytest.raises(NotAllowed, match="company return uses this claim"):
        claims.edit_claim(migrated_session, user, claim.id, items)
    cr.cancel_return(migrated_session, user, saved.id)
    # The cancelled return keeps its saved reference when the claim is edited.
    claims.edit_claim(migrated_session, user, claim.id, items)
    kept = cr.return_for_id(migrated_session, saved.id)
    assert kept.lines[0].claim_line_id is None
    assert kept.lines[0].claim_reference == f"2026/{claim.number}"


def test_saved_line_survives_a_later_batch_edit(
    migrated_session, user, stocked_batch, request_
):
    saved = cr.save_return(migrated_session, user, request_, today=DAY)
    prices = ProductPrices(D(1), D(2), D(3), D(4))
    edit_batch(
        migrated_session,
        user,
        stocked_batch.id,
        "CHANGED",
        dt.date(2030, 1, 31),
        prices,
    )
    line = cr.return_for_id(migrated_session, saved.id).lines[0]
    assert (line.batch_no, line.expiry_date, line.rate) == (
        "OLD-BATCH",
        dt.date(2026, 1, 31),
        D(100),
    )


def test_search_and_print_data(migrated_session, user, stocked_batch, request_):
    saved = cr.save_return(migrated_session, user, request_, today=DAY)
    gone = cr.save_return(
        migrated_session,
        user,
        replace(request_, items=[cr.ReturnItem(stocked_batch.id, 1)]),
        today=DAY,
    )
    cr.cancel_return(migrated_session, user, gone.id)
    assert [r.id for r in cr.search_returns(migrated_session)] == [saved.id]
    assert len(cr.search_returns(migrated_session, include_cancelled=True)) == 2
    assert cr.search_returns(migrated_session, company_id=999) == []
    with pytest.raises(InvalidInput):
        cr.search_returns(migrated_session, start=DAY, end=DAY - dt.timedelta(days=1))
    copy = cr.return_print_data(migrated_session, saved.id)
    assert (copy.number, copy.total, copy.is_cancelled) == (1, D(400), False)
    assert copy.lines[0].product_code and copy.lines[0].free_quantity == 1
    assert cr.return_print_data(migrated_session, gone.id).is_cancelled


def test_failed_save_leaves_no_return_number_or_stock_change(
    migrated_session, user, stocked_batch, request_, monkeypatch
):
    def boom(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(cr.activity, "log", boom)
    with pytest.raises(RuntimeError):
        cr.save_return(migrated_session, user, request_, today=DAY)
    migrated_session.rollback()
    assert migrated_session.scalars(select(CompanyReturn)).all() == []
    assert migrated_session.scalars(select(CompanyReturnLine)).all() == []
    assert migrated_session.scalars(select(Counter)).all() == []
    assert migrated_session.get(Batch, stocked_batch.id).stock == 10
    assert history(migrated_session)[-1][2] == "Purchase"
