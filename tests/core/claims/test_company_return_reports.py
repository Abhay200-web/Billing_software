"""WP10-B2: reports by date and company, cancelled entries left out."""

import datetime as dt
from decimal import Decimal

from pharmacy.reports.company_returns import company_return_table, damage_table
from pharmacy.services.claims import company_returns as cr
from pharmacy.services.claims import damage

DAY = dt.date(2026, 12, 16)


def test_company_return_report_totals_and_leaves_out_cancelled(
    migrated_session, user, stocked_batch
):
    company = stocked_batch.product.company_id
    kept = cr.save_return(
        migrated_session,
        user,
        cr.ReturnRequest(DAY, company, [cr.ReturnItem(stocked_batch.id, 2)]),
        today=DAY,
    )
    gone = cr.save_return(
        migrated_session,
        user,
        cr.ReturnRequest(DAY, company, [cr.ReturnItem(stocked_batch.id, 3)]),
        today=DAY,
    )
    cr.cancel_return(migrated_session, user, gone.id)
    table = company_return_table(migrated_session, DAY, DAY)
    assert len(table.rows) == 2 and table.rows[0][1] == f"2026/{kept.number}"
    assert table.rows[-1][0] == "Total" and table.rows[-1][-1] == Decimal("200.00")
    empty = company_return_table(migrated_session, DAY, DAY, company_id=999)
    assert empty.rows == [("Total", "", "", "", "", "", "", "", Decimal("0.00"))]


def test_damage_report_by_date(migrated_session, user, stocked_batch):
    damage.save_damage(
        migrated_session,
        user,
        damage.DamageRequest(DAY, [damage.DamageItem(stocked_batch.id, 2)]),
        today=DAY,
    )
    assert len(damage_table(migrated_session, DAY, DAY).rows) == 1
    assert (
        damage_table(
            migrated_session, DAY + dt.timedelta(days=1), DAY + dt.timedelta(days=2)
        ).rows
        == []
    )
