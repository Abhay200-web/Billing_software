"""WP13-B4: GST registers for sales and purchases."""

import datetime as dt
from dataclasses import replace
from types import SimpleNamespace

from pharmacy.reports.sales import SalesFilter, sales_bills, sales_lines, total_by
from pharmacy.reports.tax import add_up_tax, bought_lines, gst_percent
from pharmacy.services.billing.calculator import LineInput, calculate_bill
from pharmacy.services.purchase import entry
from pharmacy.services.purchase.calculator import TaxMode
from tests.core.billing import conftest as billing
from tests.golden import read_golden

# Fixtures shared with the billing tests.
add, save = billing.add, billing.save
money, TODAY = billing.money, billing.TODAY

DAY = dt.date(2026, 12, 13)


def test_purchases_by_tax_rate_keep_igst_apart_and_drop_cancelled(
    migrated_session, user, supplier, purchase_request
):
    session = migrated_session
    entry.save_purchase(session, user, purchase_request)
    interstate = replace(
        purchase_request,
        invoice_number="INV-2",
        tax_mode=TaxMode.IGST,
    )
    entry.save_purchase(session, user, interstate)
    cancelled = replace(purchase_request, invoice_number="INV-3")
    entry.cancel_purchase(
        session, user, entry.save_purchase(session, user, cancelled).id
    )

    rows = bought_lines(session, DAY, DAY)
    by_rate = total_by(rows, gst_percent, add_up_tax)

    # Each invoice is 221.78 taxable at 5%: the worked example in HANDOFF B12.
    assert list(by_rate) == [money("5.00")]
    total = by_rate[money("5.00")]
    assert (total.taxable, total.cgst, total.sgst, total.igst) == (
        money("443.56"),
        money("5.54"),
        money("5.54"),
        money("11.09"),
    )
    assert total.total == money("465.73")
    assert bought_lines(session, DAY, DAY, supplier_id=supplier.id) == rows
    assert bought_lines(session, DAY, DAY, supplier_id=supplier.id + 1) == []
    later = DAY + dt.timedelta(days=1)
    assert bought_lines(session, later, later) == []


def test_sales_by_tax_rate_match_the_bills(migrated_session, add, save):
    add("A1", 10)
    bills = [save(2), save(1)]
    wanted = SalesFilter(TODAY, TODAY)

    total = add_up_tax(sales_lines(migrated_session, wanted))

    register = sales_bills(migrated_session, wanted)
    assert total.taxable == sum(bill.taxable for bill in register)
    assert total.cgst == total.sgst == sum(bill.cgst for bill in bills)
    assert total.igst == money("0.00")
    assert total.total == sum(bill.net - bill.rounding for bill in bills)


def test_register_totals_match_the_legacy_bills():
    """The 20 golden bills: taxable and tax add up to the old net amounts."""
    headers, lines = read_golden("bills"), read_golden("bill_lines")
    rows = []
    for header in headers:
        inputs = [
            LineInput(
                int(line["quantity"]),
                money(line["rate"]),
                money(line["cgst_percent"]),
                money(line["sgst_percent"]),
                discount_percent=money(line["discount_percent"]),
            )
            for line in lines
            if line["bill_no"] == header["bill_no"]
        ]
        for given, amounts in zip(inputs, calculate_bill(inputs).lines, strict=True):
            rows.append(
                SimpleNamespace(
                    line=SimpleNamespace(
                        taxable=amounts.taxable,
                        cgst=amounts.cgst,
                        sgst=amounts.sgst,
                        cgst_percent=given.cgst_percent,
                        sgst_percent=given.sgst_percent,
                    )
                )
            )

    by_rate = total_by(rows, gst_percent, add_up_tax)

    assert sorted(by_rate) == [money("5"), money("12"), money("18")]
    legacy = sum(money(row["net_amount"]) - money(row["rounding"]) for row in headers)
    assert sum(total.total for total in by_rate.values()) == legacy
