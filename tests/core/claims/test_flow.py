"""WP10-T1: claims, company returns and damage entries together, and their numbers."""

import datetime as dt

import pytest

from pharmacy.common.errors import NotAllowed
from pharmacy.services.claims import claims, damage
from pharmacy.services.claims import company_returns as cr
from pharmacy.services.claims.claims import ClaimItem, ClaimRequest
from pharmacy.services.stock.verification import check_stock

DAY = dt.date(2026, 12, 16)


def claim_of(batch, quantity, day=DAY):
    return ClaimRequest(day, batch.product.company_id, [ClaimItem(batch.id, quantity)])


def return_of(batch, quantity, claim_line_id=None):
    item = cr.ReturnItem(batch.id, quantity, claim_line_id=claim_line_id)
    return cr.ReturnRequest(DAY, batch.product.company_id, [item])


def test_claim_from_entry_to_cancellation(migrated_session, user, stocked_batch):
    claim = claims.save_claim(migrated_session, user, claim_of(stocked_batch, 5))
    line_id = claim.lines[0].id
    assert stocked_batch.stock == 10  # a claim alone moves no stock

    sent = cr.save_return(
        migrated_session, user, return_of(stocked_batch, 5, line_id), today=DAY
    )
    claims.set_adjusted(migrated_session, user, claim.id, {line_id: True})
    assert stocked_batch.stock == 5
    with pytest.raises(NotAllowed):
        claims.cancel_claim(migrated_session, user, claim.id)

    cr.cancel_return(migrated_session, user, sent.id)
    assert stocked_batch.stock == 10
    # The adjustment mark still blocks the claim after the return is gone.
    with pytest.raises(NotAllowed):
        claims.cancel_claim(migrated_session, user, claim.id)

    claims.set_adjusted(migrated_session, user, claim.id, {line_id: False})
    assert claims.cancel_claim(migrated_session, user, claim.id).is_cancelled
    assert check_stock(migrated_session) == []


def test_claim_numbers_restart_on_1_april(migrated_session, user, stocked_batch):
    def numbered(day):
        saved = claims.save_claim(
            migrated_session, user, claim_of(stocked_batch, 1, day)
        )
        return saved.financial_year, saved.number

    assert numbered(DAY) == (2026, 1)
    assert numbered(dt.date(2027, 3, 31)) == (2026, 2)
    assert numbered(dt.date(2027, 4, 1)) == (2027, 1)
    # An entry dated back into the old year carries on that year's series.
    assert numbered(DAY) == (2026, 3)


def test_each_document_has_its_own_series_and_never_reuses_a_number(
    migrated_session, user, stocked_batch
):
    def save_all():
        claim = claims.save_claim(migrated_session, user, claim_of(stocked_batch, 1))
        sent = cr.save_return(
            migrated_session, user, return_of(stocked_batch, 1), today=DAY
        )
        entry = damage.save_damage(
            migrated_session,
            user,
            damage.DamageRequest(DAY, [damage.DamageItem(stocked_batch.id, 1)]),
            today=DAY,
        )
        return claim, sent, entry

    claim, sent, entry = save_all()
    assert [claim.number, sent.number, entry.number] == [1, 1, 1]

    claims.cancel_claim(migrated_session, user, claim.id)
    cr.cancel_return(migrated_session, user, sent.id)
    damage.cancel_damage(migrated_session, user, entry.id)

    assert [document.number for document in save_all()] == [2, 2, 2]
