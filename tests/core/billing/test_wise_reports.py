"""WP11-B3: billed items and the "More reports" and "Summary reports" pages."""

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.sales import SalesFilter, add_up, sales_bills, sales_lines
from pharmacy.reports.wise import billed_items, wise_bills, wise_lines
from tests.core.billing import test_sales_report
from tests.core.billing.conftest import TODAY

shop = test_sales_report.shop  # the fixture: two companies, salesmen and routes

WANTED = SalesFilter(TODAY, TODAY)


def group_totals(table, prefix="TOTAL "):
    """The outermost group totals: name -> total column."""
    return {
        row[0].removeprefix(prefix): row[-1]
        for row in table.rows
        if row[0].startswith(prefix) and row[0] != "TOTAL"
    }


def test_more_reports_group_the_lines_and_every_group_adds_up(migrated_session, shop):
    table = wise_lines(migrated_session, WANTED, ["salesman", "company"])

    everything = add_up(sales_lines(migrated_session, WANTED))
    assert table.rows[-1][0] == "TOTAL"
    assert table.rows[-1][-1] == everything.total
    salesmen = group_totals(table)  # the outer groups are not indented
    assert set(salesmen) == {"RAVI", "ANU"}
    assert sum(salesmen.values()) == everything.total
    assert any(row[0] == "SALESMAN: RAVI" for row in table.rows)
    assert any("COMPANY: OTHER LABS" in row[0].upper() for row in table.rows)


def test_more_reports_without_levels_is_the_lines_and_a_total(migrated_session, shop):
    table = wise_lines(migrated_session, WANTED)

    assert len(table.rows) == 3 + 1  # three lines and the total
    assert table.rows[0][2] == f"{shop.both.financial_year}/{shop.both.number}"


def test_the_lines_can_be_limited_to_a_product_batch_or_division(
    migrated_session, shop
):
    both = sales_lines(migrated_session, WANTED)
    other_product = next(r.product for r in both if r.product.company == shop.other)

    only_other = sales_lines(
        migrated_session, SalesFilter(TODAY, TODAY, product_id=other_product.id)
    )
    by_batch = sales_lines(migrated_session, SalesFilter(TODAY, TODAY, batch_no="A1"))
    none = sales_lines(migrated_session, SalesFilter(TODAY, TODAY, batch_no="ZZ"))

    assert [r.product.id for r in only_other] == [other_product.id]
    assert {r.line.batch_no for r in by_batch} == {"A1"} and len(by_batch) == 2
    assert none == []
    with pytest.raises(InvalidInput):
        sales_bills(migrated_session, SalesFilter(TODAY, TODAY, batch_no="A1"))


def test_summary_reports_group_the_bills_and_total_their_net_amounts(
    migrated_session, shop
):
    table = wise_bills(migrated_session, WANTED, ["route"])

    bills = sales_bills(migrated_session, WANTED)
    assert table.rows[-1][-1] == sum(bill.net for bill in bills)
    totals = group_totals(table)
    assert set(totals) == {"TOWN", "COAST"}
    assert sum(totals.values()) == table.rows[-1][-1]


def test_a_level_must_be_known_and_used_once(migrated_session, shop):
    with pytest.raises(InvalidInput):
        wise_lines(migrated_session, WANTED, ["colour"])
    with pytest.raises(InvalidInput):
        wise_lines(migrated_session, WANTED, ["route", "route"])
    with pytest.raises(InvalidInput):
        wise_bills(migrated_session, WANTED, ["product"])


def test_billed_items_count_pieces_and_list_the_batches(migrated_session, shop):
    table = billed_items(migrated_session, WANTED)

    by_company = {row[0]: row for row in table.rows}
    assert by_company["SAMPLE PHARMA"][4] == 3  # 2 and 1 on two bills
    assert by_company["SAMPLE PHARMA"][5] == "A1"
    assert by_company["OTHER LABS"][4] == 1
    assert [row[0] for row in table.rows] == sorted(by_company)
