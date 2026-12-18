"""WP11-B2: sales return notewise report, register, ledger and sales less returns."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest

from pharmacy.reports.sales import SalesFilter
from pharmacy.reports.sales_returns import (
    add_up_returns,
    ledger_table,
    net_sales,
    notewise_table,
    register_table,
    sales_returns,
)
from pharmacy.services.returns import sales_returns as returns
from pharmacy.services.returns.sales_calculator import ReturnQuantity
from tests.core.billing import conftest as billing

add, save, hospital = billing.add, billing.save, billing.hospital
DAY = billing.TODAY
D = Decimal
ALL = SalesFilter(DAY - dt.timedelta(days=30), DAY)


def give_back(session, user, bill, quantity):
    items = [ReturnQuantity(bill.lines[0].id, quantity)]
    return returns.save_return(
        session, user, returns.ReturnRequest(bill.id, DAY, items)
    )


@pytest.fixture
def shop(migrated_session, user, add, save, hospital):
    add("R1", 60)
    part = save(10, is_cash=False, customer_id=hospital.id)
    whole = save(4, is_cash=False, customer_id=hospital.id)
    undone = save(3)
    kept = give_back(migrated_session, user, part, 2)
    full = give_back(migrated_session, user, whole, 4)
    gone = give_back(migrated_session, user, undone, 1)
    returns.cancel_return(migrated_session, user, gone.id)
    return part, whole, kept, full


def test_active_returns_only_and_totals(migrated_session, shop):
    _, _, kept, full = shop
    found = sales_returns(migrated_session, ALL)
    assert [row.id for row in found] == [kept.id, full.id]
    total = add_up_returns(found)
    assert total.returns == 2
    assert (total.product_value, total.cgst, total.sgst) == (D(600), D(10), D(10))
    assert total.net == kept.net + full.net == D(620)


def test_register_has_a_row_per_return_and_a_total(migrated_session, shop):
    table = register_table(migrated_session, ALL)
    assert len(table.rows) == 3
    assert [row[6] for row in table.rows[:2]] == ["No", "Yes"]
    assert table.rows[-1][0] == "TOTAL"
    assert table.rows[-1][-1] == D(620)
    assert all(len(row) == len(table.headers) for row in table.rows)


def test_notewise_lists_lines_with_a_total_for_each_return(migrated_session, shop):
    table = notewise_table(migrated_session, ALL)
    labels = [row[0] for row in table.rows]
    assert labels[-1] == "TOTAL"
    assert sum(label.startswith("TOTAL ") for label in labels) == 2
    first = table.rows[0]
    assert first[6] == 2 and first[8] == D(200)
    assert all(len(row) == len(table.headers) for row in table.rows)
    assert table.rows[-1][-1] == D(620)


def test_ledger_groups_by_customer(migrated_session, shop):
    table = ledger_table(migrated_session, ALL)
    assert table.rows[-1][-1] == D(620)
    assert all(len(row) == len(table.headers) for row in table.rows)
    subtotals = [row for row in table.rows if str(row[0]).startswith("TOTAL ")]
    assert [row[0] for row in subtotals] == ["TOTAL CITY HOSPITAL"]
    assert subtotals[0][-1] == D(620)


def test_filters_use_the_return_date_and_the_bills_customer(
    migrated_session, shop, hospital
):
    assert (
        sales_returns(
            migrated_session,
            replace(
                ALL, date_from=DAY + dt.timedelta(1), date_to=DAY + dt.timedelta(2)
            ),
        )
        == []
    )
    credit = sales_returns(migrated_session, replace(ALL, customer_id=hospital.id))
    assert len(credit) == 2
    assert sales_returns(migrated_session, replace(ALL, is_cash=True)) == []


def test_net_sales_subtracts_returns_without_changing_other_reports(
    migrated_session, shop
):
    sold, back = net_sales(migrated_session, ALL)
    assert back == D(620)
    assert sold == D(1050) + D(420) + D(315)
