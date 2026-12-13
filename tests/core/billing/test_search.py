"""WP07-B4: item, bill and receipt search, and the dummy bill."""

import datetime as dt

from sqlalchemy import func, select

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.billing.bills import (
    BillRequest,
    SaleItem,
    cancel_bill,
    dummy_bill,
)
from pharmacy.services.billing.search import (
    bill_payments,
    item_batches,
    search_bills,
    search_items,
    search_receipts,
)
from pharmacy.services.purchase import entry
from pharmacy.services.receipts.receipts import cancel_receipt
from tests.core.billing.conftest import TODAY, money
from tests.core.purchase import conftest as purchases
from tests.core.receipts import conftest as receipts

# Fixtures shared with the purchase and receipt tests.
supplier, purchase_item = purchases.supplier, purchases.purchase_item
purchase_request = purchases.purchase_request
bills, receive = receipts.bills, receipts.receive

DAY = dt.timedelta(days=1)


def ids(rows) -> list[int]:
    return [row.id for row in rows]


def test_items_by_name_company_supplier_and_stock(
    migrated_session, user, product, supplier, purchase_request
):
    def find(text="", **options):
        return ids(search_items(migrated_session, text, **options))

    assert find(product.name[:4].lower(), company_id=product.company_id) == [product.id]
    assert find(company_id=999) == []
    assert find(supplier_id=supplier.id) == []
    assert find(in_stock_only=True) == []

    entry.save_purchase(migrated_session, user, purchase_request)

    assert find(supplier_id=supplier.id, in_stock_only=True) == [product.id]


def test_batches_show_stock_and_supplier(
    migrated_session, user, product, add, save, supplier, purchase_request
):
    add("EMPTY", 2)
    save(2)  # sells all of it
    add("OLD", 3)
    entry.save_purchase(migrated_session, user, purchase_request)

    found = item_batches(migrated_session, product.id)

    assert [
        (row.batch.batch_no, row.batch.stock, row.supplier_name) for row in found
    ] == [
        ("OLD", 3, ""),
        ("LOT-A", 8, supplier.name),
    ]
    assert len(item_batches(migrated_session, product.id, in_stock_only=False)) == 3


def test_bills_by_number_name_date_and_including_cancelled(
    migrated_session, user, bills, save
):
    first, second, third = bills
    walk_in = save(1)
    cancel_bill(migrated_session, user, third.id)

    def find(**options):
        return ids(search_bills(migrated_session, **options))

    assert find(number=first.number) == [first.id]
    assert find(customer_name="hospital") == [third.id, second.id, first.id]
    assert find(date_from=TODAY, date_to=TODAY) == [walk_in.id, third.id]
    assert find(salesman_id=999) == []


def test_receipts_and_what_paid_a_bill(migrated_session, user, bills, receive):
    first = receive("150.00")
    cancelled = receive("10.00")
    cancel_receipt(migrated_session, user, cancelled.id)
    later = receive("60.00", receipt_date=TODAY + DAY)

    def find(**options):
        return ids(search_receipts(migrated_session, **options))

    assert find(customer_name="city") == [later.id, cancelled.id, first.id]
    assert find(number=first.number) == [first.id]
    assert find(date_from=TODAY + DAY) == [later.id]
    assert [
        (receipt.id, amount)
        for receipt, amount in bill_payments(migrated_session, bills[1].id)
    ] == [(first.id, money("45.00")), (later.id, money("60.00"))]


def test_dummy_bill_shows_totals_and_keeps_nothing(
    migrated_session, user, product, add, save, logged
):
    batch = add("A", 10)
    before = logged()
    movements = select(func.count()).select_from(StockMovement)
    moved = migrated_session.scalar(movements)
    request = BillRequest(TODAY, True, [SaleItem(product.id, 2)], customer_name="Trial")

    shown = dummy_bill(migrated_session, request, today=TODAY)

    assert (shown.id, shown.number, shown.net) == (None, 0, money("210"))
    assert [(line.batch_no, line.quantity) for line in shown.lines] == [("A", 2)]
    migrated_session.refresh(batch)
    assert batch.stock == 10
    assert migrated_session.scalar(select(func.count()).select_from(Bill)) == 0
    assert migrated_session.scalar(movements) == moved
    assert logged() == before
    assert save(1).number == 1  # no bill number was used
