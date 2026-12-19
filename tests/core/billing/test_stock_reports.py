"""WP12-B1: stock register, closing register, ledger, status and valuation."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Division
from pharmacy.reports.export import Table
from pharmacy.reports.stock import (
    closing_register,
    division_valuation,
    register_table,
    stock_and_sales_status,
    stock_ledger,
)
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.claims import damage
from pharmacy.services.stock.posting import Movement, Reason, post
from tests.core.billing import conftest as billing

add, save = billing.add, billing.save
TODAY = billing.TODAY
D = Decimal


def records(table: Table) -> list[dict]:
    return [dict(zip(table.headers, row, strict=True)) for row in table.rows]


def test_register_has_every_company_and_a_total_row(
    migrated_session, user, product, add, save
):
    add("A1", 50)
    save(3)
    table = register_table(migrated_session, TODAY, TODAY)
    rows = records(table)
    assert [r["Code"] for r in rows] == [product.code, "Total"]
    assert (rows[0]["Opening"], rows[0]["Sales"], rows[0]["Closing"]) == (50, 3, 47)
    assert rows[-1]["Closing"] == 47
    assert rows[-1]["Closing value"] == 47 * product.purchase_rate
    assert (
        records(register_table(migrated_session, TODAY, TODAY, company_id=999))[-1][
            "Closing"
        ]
        == 0
    )


def test_closing_register_for_today_and_for_an_earlier_day(
    migrated_session, user, product, add, save
):
    add("A1", 50)
    save(3)
    cancel_bill(migrated_session, user, save(10).id)
    now = records(closing_register(migrated_session, TODAY))
    assert (now[0]["Closing"], now[-1]["Closing"]) == (47, 47)
    assert now[0]["Value"] == 47 * product.purchase_rate
    january = records(closing_register(migrated_session, dt.date(2026, 1, 31)))
    assert january[0]["Closing"] == 50
    before = records(closing_register(migrated_session, dt.date(2025, 12, 31)))
    assert [r["Code"] for r in before] == ["Total"] and before[0]["Value"] == 0


def test_ledger_has_a_running_balance_that_ends_at_the_closing_stock(
    migrated_session, user, product, add, save
):
    add("A1", 50)
    save(3)
    cancel_bill(migrated_session, user, save(10).id)
    ledger = stock_ledger(migrated_session, product.id, dt.date(2026, 1, 1), TODAY)
    rows = records(ledger)
    assert rows[0]["Reason"] == "Opening"
    assert rows[0]["Balance"] == 0
    assert rows[-1]["Reason"] == "Closing" and rows[-1]["Balance"] == 47
    # Purchase 50, sale 3, sale 10, cancel of the sale of 10.
    assert [(r["In"], r["Out"]) for r in rows[1:-1]] == [
        (50, 0),
        (0, 3),
        (0, 10),
        (10, 0),
    ]
    assert [r["Balance"] for r in rows[1:-1]] == [50, 47, 37, 47]
    later = records(stock_ledger(migrated_session, product.id, TODAY, TODAY))
    assert later[0]["Balance"] == 50 and later[-1]["Balance"] == 47


def test_ledger_and_registers_refuse_bad_input(migrated_session, product):
    with pytest.raises(InvalidInput, match="Choose a product"):
        stock_ledger(migrated_session, 999, TODAY, TODAY)
    with pytest.raises(InvalidInput, match="start date"):
        stock_ledger(migrated_session, product.id, TODAY, TODAY - dt.timedelta(days=1))
    with pytest.raises(InvalidInput, match="start date"):
        register_table(migrated_session, TODAY, TODAY - dt.timedelta(days=1))
    with pytest.raises(InvalidInput):
        closing_register(migrated_session, "2026-12-12")  # type: ignore[arg-type]


def test_damage_and_company_return_leave_the_closing_register_right(
    migrated_session, user, product, add
):
    batch = add("A1", 20)
    damage.save_damage(
        migrated_session,
        user,
        damage.DamageRequest(TODAY, [damage.DamageItem(batch.id, 4)]),
        today=TODAY,
    )
    post(migrated_session, [Movement(batch, -1)], Reason.COMPANY_RETURN, "CR/1", TODAY)
    migrated_session.commit()
    (row, total) = records(closing_register(migrated_session, TODAY))
    assert row["Closing"] == total["Closing"] == 15
    (reg, _) = records(register_table(migrated_session, TODAY, TODAY))
    assert (reg["Damage"], reg["Other"], reg["Closing"]) == (4, -1, 15)


def test_status_shows_the_monthly_closing_figures_and_stock_now(
    migrated_session, product, add
):
    add("A1", 12)
    product.opening_stock, product.last_month_opening_stock = 10, 8
    product.two_months_ago_opening_stock, product.last_month_sales = 5, 7
    migrated_session.commit()
    (row,) = records(stock_and_sales_status(migrated_session))
    assert (
        row["Opening two months ago"],
        row["Opening last month"],
        row["Opening"],
        row["Last month sales"],
        row["Stock now"],
    ) == (5, 8, 10, 7, 12)


def test_valuation_groups_by_company_and_division_and_adds_up(
    migrated_session, product, add
):
    add("A1", 10)
    division = Division(company_id=product.company_id, number=1, name="Surgical")
    migrated_session.add(division)
    migrated_session.flush()
    product.division_id = division.id
    migrated_session.commit()
    rows = records(division_valuation(migrated_session, TODAY))
    assert [(r["Division"], r["Quantity"]) for r in rows] == [
        ("Surgical", 10),
        ("", 10),
    ]
    assert rows[0]["Value"] == rows[-1]["Value"] == 10 * product.purchase_rate
    product.division_id = None
    migrated_session.commit()
    assert records(division_valuation(migrated_session, TODAY))[0]["Division"] == (
        "No division"
    )
    empty = records(division_valuation(migrated_session, TODAY, company_id=999))
    assert empty == [{"Company": "Total", "Division": "", "Quantity": 0, "Value": 0}]
