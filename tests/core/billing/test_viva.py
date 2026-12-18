"""WP13-B5: the daily file for Viva."""

from dataclasses import replace

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.viva import viva_lines, write_viva_file
from pharmacy.services.purchase import entry
from pharmacy.services.returns import sales_returns as returns
from pharmacy.services.returns.sales_calculator import ReturnQuantity
from pharmacy.services.settings import update_settings
from tests.core.billing import conftest as billing
from tests.core.purchase import conftest as purchase

# Fixtures shared with the billing and purchase tests.
add, save = billing.add, billing.save
supplier = purchase.supplier
purchase_item, purchase_request = purchase.purchase_item, purchase.purchase_request
TODAY = billing.TODAY


def test_the_day_file_has_bought_sold_and_stock_in_the_old_layout(
    migrated_session, data_folder, user, product, add, save, purchase_request
):
    update_settings(migrated_session, user, {"viva_company_id": product.company_id})
    add("A1", 50)
    save(3)
    # 7 paid and 1 free pieces bought today.
    entry.save_purchase(
        migrated_session, user, replace(purchase_request, entry_date=TODAY)
    )

    assert viva_lines(migrated_session, TODAY) == [
        (product.code, product.name, 7, 3, 55)
    ]
    path = write_viva_file(migrated_session, TODAY)

    assert path == data_folder / "exports" / "viva" / "12122026.TXT"
    assert path.read_bytes() == (
        b"12/12/2026\r\n"
        + f"{product.code:<7}|{product.name:<30}|7     |3     |55    \r\n".encode()
    )


def test_a_sales_return_is_taken_off_the_pieces_sold(
    migrated_session, user, product, add, save
):
    update_settings(migrated_session, user, {"viva_company_id": product.company_id})
    add("A1", 50)
    bill = save(3)
    items = [ReturnQuantity(bill.lines[0].id, 1)]
    returns.save_return(
        migrated_session, user, returns.ReturnRequest(bill.id, TODAY, items)
    )

    # 3 sold, 1 came back: 2 sold, and the piece is back on the shelf.
    assert viva_lines(migrated_session, TODAY) == [
        (product.code, product.name, 0, 2, 48)
    ]


def test_a_day_with_no_movement_still_lists_the_stock(
    migrated_session, user, product, add
):
    update_settings(migrated_session, user, {"viva_company_id": product.company_id})
    add("A1", 50)

    assert viva_lines(migrated_session, TODAY) == [
        (product.code, product.name, 0, 0, 50)
    ]


def test_the_viva_company_must_be_chosen(migrated_session, product):
    with pytest.raises(InvalidInput, match="Viva company"):
        write_viva_file(migrated_session, TODAY)
