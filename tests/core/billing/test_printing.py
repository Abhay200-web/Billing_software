"""WP07-B5: the data on a printed bill."""

from sqlalchemy import func, select

from pharmacy.common.rupees import rupees_in_words
from pharmacy.db.models.billing import Bill
from pharmacy.services import settings
from pharmacy.services.billing.bills import (
    BillRequest,
    SaleItem,
    cancel_bill,
    dummy_bill,
)
from pharmacy.services.billing.printing import bill_print_data, dummy_print_data
from tests.core.billing.conftest import TODAY, money


def test_a_saved_bill_has_every_field(
    migrated_session, user, product, hospital, add, save
):
    settings.update_settings(
        migrated_session,
        user,
        {"shop_name": "Test Surgicals", "phone_1": "111", "drug_licence_1": "DL-20"},
    )
    hospital.place, hospital.drug_licence_1 = "Thrissur", "DL-99"
    migrated_session.commit()
    add("B1", 20)
    items = [
        SaleItem(
            product.id,
            3,
            free_quantity=1,
            item_discount_percent=money("10"),
        )
    ]
    bill = save(
        items=items,
        is_cash=False,
        customer_id=hospital.id,
        bill_discount=money("5.00"),
    )

    data = bill_print_data(migrated_session, bill.id)

    assert (data.shop.name, data.shop.phones, data.shop.drug_licences) == (
        "Test Surgicals",
        ("111",),
        ("DL-20",),
    )
    assert (data.buyer.name, data.buyer.place, data.buyer.gstin) == (
        "CITY HOSPITAL",
        "Thrissur",
        "32ABCDE1234F1Z5",
    )
    assert data.buyer.drug_licences == ("DL-99",)
    assert (data.number, data.is_cash, data.not_a_bill) == (bill.number, False, False)
    line = data.lines[0]
    assert (line.product_name, line.mfr, line.batch_no) == (
        product.name,
        product.mfr,
        "B1",
    )
    assert (line.quantity, line.free_quantity) == (3, 1)
    assert (line.amount, line.discount, line.taxable) == (
        money("300.00"),
        money("30.00"),
        money("270.00"),
    )
    assert [(row.taxable, row.tax) for row in data.tax_rows] == [
        (data.taxable, data.cgst + data.sgst)
    ]
    assert (
        data.amount
        - data.discount
        + data.cgst
        + data.sgst
        - data.cash_discount
        + data.rounding
        == data.net
        == bill.net
    )
    # The words are of the whole-rupee net amount and already end with "Only".
    assert data.amount_in_words == rupees_in_words(bill.net)
    assert (
        data.amount_in_words.endswith("Only")
        and "Only Only" not in data.amount_in_words
    )


def test_later_bills_of_the_day_and_cancelled_bills(
    migrated_session, user, hospital, add, save
):
    add("B1", 20)
    first = save(customer_id=hospital.id)
    second = save(customer_id=hospital.id)
    cancel_bill(migrated_session, user, first.id)

    assert bill_print_data(migrated_session, first.id).is_cancelled
    assert bill_print_data(migrated_session, second.id).earlier_bills_today == 1


def test_a_dummy_bill_is_marked_and_has_no_number(migrated_session, product, add):
    add("B1", 20)
    request = BillRequest(TODAY, True, [SaleItem(product.id, 2)], customer_name="Try")
    bill = dummy_bill(migrated_session, request, today=TODAY)

    data = dummy_print_data(migrated_session, bill)

    assert data.not_a_bill and data.number is None
    assert data.net == bill.net and data.lines[0].quantity == 2
    assert data.amount_in_words == rupees_in_words(bill.net)
    assert migrated_session.scalar(select(func.count()).select_from(Bill)) == 0
