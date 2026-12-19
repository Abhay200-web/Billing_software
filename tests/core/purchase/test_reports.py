"""WP12-B3 reports read saved documents and preserve Decimal totals."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports import purchase as reports
from pharmacy.reports.export import write_table
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase import entry, returns
from pharmacy.services.purchase.calculator import TaxMode
from pharmacy.services.stock.batches import edit_batch
from pharmacy.services.stock.transfer import transfer_product

D = Decimal
DAY = dt.date(2026, 12, 13)
NEXT = DAY + dt.timedelta(days=1)
REPORTS = (
    reports.register_table,
    reports.ledger_table,
    reports.supplierwise_table,
    reports.return_ledger_table,
)


def test_register_counts_header_once_and_keeps_charges_and_rounding(
    migrated_session,
    user,
    purchase_request,
    purchase_item,
):
    request = replace(
        purchase_request,
        items=[purchase_item, replace(purchase_item, batch_no="LOT-B")],
        other_charges=D("1.00"),
        supplier_invoice_total=D("467.00"),
    )
    saved = entry.save_purchase(migrated_session, user, request)
    table = reports.register_table(migrated_session, DAY, DAY)
    assert len(table.rows) == 2
    assert table.rows[0][:7] == (
        "2026/1",
        DAY,
        "INV-1",
        dt.date(2026, 12, 12),
        saved.supplier_name,
        saved.supplier_gstin,
        saved.tax_mode,
    )
    assert table.rows[-1][7:] == (
        D("466.90"),
        D("23.34"),
        D("443.56"),
        D("11.08"),
        D("11.08"),
        D("0.00"),
        D("1.00"),
        D("0.28"),
        D("467.00"),
    )
    ledger = reports.ledger_table(migrated_session, DAY, DAY)
    assert ledger.rows[-1][11:] == (
        14,
        2,
        D("466.90"),
        D("23.34"),
        D("443.56"),
        D("11.08"),
        D("11.08"),
        D("0.00"),
        D("465.72"),
    )


def test_purchase_period_is_inclusive_and_uses_entry_date_and_supplier(
    migrated_session,
    user,
    purchase_request,
):
    entry.save_purchase(migrated_session, user, purchase_request)
    other = create_supplier(
        migrated_session, user, "2", SupplierDetails("Other supplier")
    )
    entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            supplier_id=other.id,
            entry_date=NEXT,
        ),
    )
    entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            invoice_number="INV-OUT",
            entry_date=NEXT + dt.timedelta(days=1),
        ),
    )
    assert reports.register_table(migrated_session, DAY, NEXT).rows[-1][-1] == D(
        "466.00"
    )
    assert reports.ledger_table(migrated_session, NEXT, NEXT).rows[-1][11:13] == (7, 1)
    table = reports.supplierwise_table(migrated_session, DAY, NEXT)
    assert [row[:3] for row in table.rows] == [
        ("2", "OTHER SUPPLIER", 1),
        ("1", "SAMPLE SUPPLIER", 1),
        ("Total", None, 2),
    ]
    for report in REPORTS[:3]:
        filtered = report(migrated_session, DAY, NEXT, supplier_id=other.id)
        assert len(filtered.rows) == 2
    # The invoice date is earlier than entry and does not select the purchase.
    assert (
        len(
            reports.register_table(
                migrated_session, DAY - dt.timedelta(days=1), DAY - dt.timedelta(days=1)
            ).rows
        )
        == 1
    )


def test_cancelled_purchases_and_returns_are_excluded(
    migrated_session,
    user,
    purchase_request,
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    returned = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            saved.id,
            NEXT,
            [returns.ReturnItem(saved.lines[0].id, 2, 1)],
        ),
        today=NEXT,
    )
    assert len(reports.return_ledger_table(migrated_session, NEXT, NEXT).rows) == 2
    returns.cancel_return(migrated_session, user, returned.id)
    entry.cancel_purchase(migrated_session, user, saved.id)
    for report in REPORTS:
        table = report(migrated_session, DAY, NEXT)
        assert len(table.rows) == 1
        assert table.rows[-1][-1] == D("0.00")


def test_line_reports_keep_snapshots_and_follow_product_transfer(
    migrated_session,
    user,
    purchase_request,
):
    saved = entry.save_purchase(migrated_session, user, purchase_request)
    line = saved.lines[0]
    returned = returns.save_return(
        migrated_session,
        user,
        returns.ReturnRequest(
            saved.id,
            NEXT,
            [returns.ReturnItem(line.id, 2, 1)],
        ),
        today=NEXT,
    )
    before = reports.return_ledger_table(migrated_session, NEXT, NEXT)
    assert before.rows[0][11:13] == (2, 1)
    assert before.rows[-1][-1] == returned.net
    assert len(reports.return_ledger_table(migrated_session, DAY, DAY).rows) == 1
    assert (
        len(
            reports.return_ledger_table(
                migrated_session, NEXT, NEXT, supplier_id=999
            ).rows
        )
        == 1
    )
    edit_batch(
        migrated_session,
        user,
        line.batch_id,
        batch_no="CHANGED",
        expiry_date=dt.date(2030, 1, 31),
        prices=ProductPrices(D("99.00"), D("88.00"), D("90.00"), D("95.00")),
    )
    company = create_company(
        migrated_session, user, "13", CompanyDetails("New company", "NEW")
    )
    transfer_product(migrated_session, user, line.product_id, company.id)
    for report, day in (
        (reports.ledger_table, DAY),
        (reports.return_ledger_table, NEXT),
    ):
        table = report(migrated_session, day, day)
        row = table.rows[0]
        assert row[4] == company.code + "0001"
        assert row[6] == "NEW COMPANY"
        assert row[7:11] == ("LOT-A", dt.date(2028, 12, 31), D("50.00"), D("33.35"))
    assert (
        reports.return_ledger_table(migrated_session, NEXT, NEXT).rows[0][11:]
        == before.rows[0][11:]
    )


def test_igst_and_financial_year_references(migrated_session, user, purchase_request):
    old = replace(
        purchase_request,
        entry_date=dt.date(2026, 3, 31),
        invoice_date=dt.date(2026, 3, 30),
        tax_mode=TaxMode.IGST,
    )
    entry.save_purchase(migrated_session, user, old)
    entry.save_purchase(
        migrated_session,
        user,
        replace(
            old,
            entry_date=dt.date(2026, 4, 1),
            invoice_number="INV-2",
        ),
    )
    table = reports.register_table(
        migrated_session, old.entry_date, dt.date(2026, 4, 1)
    )
    assert [row[0] for row in table.rows] == ["2025/1", "2026/1", "Total"]
    assert table.rows[-1][10:13] == (D("0.00"), D("0.00"), D("22.18"))
    assert table.rows[-1][-1] == D("466.00")


@pytest.mark.parametrize("report", REPORTS)
def test_reports_validate_dates_and_export_empty_period(
    migrated_session, tmp_path, report
):
    with pytest.raises(InvalidInput, match="start date"):
        report(migrated_session, NEXT, DAY)
    table = report(migrated_session, DAY, NEXT)
    assert len(table.rows) == 1
    assert all(len(row) == len(table.headers) for row in table.rows)
    assert isinstance(table.rows[-1][-1], D)
    assert write_table(tmp_path / f"{report.__name__}.csv", table).is_file()
