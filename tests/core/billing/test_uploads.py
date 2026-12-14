"""WP15-B3: the stock and sales files for companies."""

import csv
import datetime as dt

import pytest
from openpyxl import load_workbook

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.export import Table, write_table
from pharmacy.reports.uploads import (
    company_customer_sales,
    customer_sales,
    stock_register,
    write_uploads,
)
from pharmacy.services.billing.bills import (
    BillRequest,
    SaleItem,
    cancel_bill,
    save_bill,
)
from pharmacy.services.purchase import entry
from tests.core.billing import conftest as billing
from tests.core.purchase import conftest as purchase

# Fixtures shared with the billing and purchase tests.
add, save, hospital = billing.add, billing.save, billing.hospital
supplier = purchase.supplier
purchase_item, purchase_request = purchase.purchase_item, purchase.purchase_request
money, TODAY = billing.money, billing.TODAY

NEXT_DAY = TODAY + dt.timedelta(days=1)


def records(table: Table) -> list[dict]:
    return [dict(zip(table.headers, row, strict=True)) for row in table.rows]


def test_stock_register_adds_up_and_is_right_for_an_earlier_period(
    migrated_session, user, product, add, save
):
    add("A1", 50)  # bought in January
    save(3)
    cancel_bill(migrated_session, user, save(10).id)

    (row,) = records(stock_register(migrated_session, TODAY, TODAY, product.company_id))
    assert (row["Opening"], row["Sales"], row["Closing"]) == (50, 3, 47)
    assert row["Sales value"] == money("300.00")
    assert row["Closing value"] == 47 * product.purchase_rate

    january = stock_register(
        migrated_session, dt.date(2026, 1, 1), dt.date(2026, 1, 31), product.company_id
    )
    (row,) = records(january)
    assert (row["Opening"], row["Purchase"], row["Sales"], row["Closing"]) == (
        0,
        50,
        0,
        50,
    )


def test_free_goods_and_the_supplier_invoice_of_what_a_customer_bought(
    migrated_session, user, product, purchase_request, hospital
):
    session = migrated_session
    entry.save_purchase(session, user, purchase_request)  # 7 and 1 free
    request = BillRequest(
        NEXT_DAY,
        False,
        [SaleItem(product.id, 2, free_quantity=1)],
        customer_id=hospital.id,
    )
    save_bill(session, user, request, today=NEXT_DAY)

    (row,) = records(stock_register(session, TODAY, NEXT_DAY, product.company_id))
    assert (row["Purchase"], row["Purchase free"]) == (7, 1)
    assert (row["Sales"], row["Sales free"], row["Closing"]) == (2, 1, 5)

    claim = company_customer_sales(
        session, TODAY, NEXT_DAY, product.company_id, hospital.id
    )
    line, total = records(claim)
    assert (line["Invoice no"], line["Invoice date"]) == ("INV-1", TODAY)
    assert (line["Quantity"], line["Amount"]) == (2, money("80.00"))
    assert total["Amount"] == money("80.00")


def test_sales_are_listed_customer_by_customer_with_totals(
    migrated_session, product, add, save, hospital
):
    add("A1", 50)
    save(1)
    save(2, customer_id=hospital.id)

    rows = records(customer_sales(migrated_session, TODAY, TODAY, product.company_id))

    assert [(r["Customer"], r["Quantity"], r["Value"]) for r in rows] == [
        ("CITY HOSPITAL", 2, money("200.00")),
        ("Customer total", None, money("200.00")),
        (rows[2]["Customer"], 1, money("100.00")),
        ("Customer total", None, money("100.00")),
        ("Grand total", None, money("300.00")),
    ]


def test_uploads_go_in_the_company_folder_and_open_in_excel(
    migrated_session, data_folder, product, add, save
):
    add("A1", 50)
    product.company.ftp_folder = "SAMPLE"
    migrated_session.commit()
    save(2)

    files = write_uploads(migrated_session, TODAY, TODAY)

    folder = data_folder / "exports" / "upload" / "SAMPLE"
    assert files == [folder / "stock.xlsx", folder / "sales.xlsx"]
    sheet = load_workbook(folder / "stock.xlsx").active
    assert [cell.value for cell in sheet[1]][:3] == ["Code", "Product", "Packing"]
    assert sheet["Q2"].value == 48  # closing

    # No sales that day: yesterday's sales file must not be sent again.
    write_uploads(migrated_session, NEXT_DAY, NEXT_DAY)
    assert not (folder / "sales.xlsx").exists()


def test_a_folder_name_cannot_leave_the_export_folder(migrated_session, product):
    product.company.ftp_folder = "..\\OUT"
    migrated_session.commit()

    with pytest.raises(InvalidInput, match="not a folder name"):
        write_uploads(migrated_session, TODAY, TODAY)


def test_text_is_never_written_as_a_formula(tmp_path):
    table = Table(("Name", "Amount"), [("=1+1", money("5.50"))])

    write_table(tmp_path / "a.xlsx", table)
    write_table(tmp_path / "a.csv", table)

    cell = load_workbook(tmp_path / "a.xlsx").active["A2"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")
    with (tmp_path / "a.csv").open(encoding="utf-8-sig", newline="") as file:
        assert list(csv.reader(file)) == [["Name", "Amount"], ["'=1+1", "5.50"]]
    with pytest.raises(InvalidInput):
        write_table(tmp_path / "a.pdf", table)
