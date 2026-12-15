"""WP15-B4: the files for the OrderPro handheld app."""

import datetime as dt

from pharmacy.reports.orderpro import write_orderpro_files
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.masters.customers import CustomerDetails, create_customer
from pharmacy.services.masters.offers import OfferDetails, create_offer
from tests.core.billing import conftest as billing

# Fixtures shared with the billing tests.
add, save, hospital = billing.add, billing.save, billing.hospital
TODAY = billing.TODAY


def test_only_credit_bills_still_owing_and_every_customer_are_written(
    migrated_session, data_folder, user, add, save, hospital
):
    add("A1", 50)
    create_customer(
        migrated_session, user, "2", CustomerDetails("Apex, Medicals", place="Town")
    )
    credit = {"customer_id": hospital.id, "is_cash": False}
    owing = save(1, **credit)
    save(1)  # cash
    cancel_bill(migrated_session, user, save(1, **credit).id)
    # Rs 5 or less left to pay is not sent.
    small = save(1, **credit)
    small.amount_received = small.net - 5
    migrated_session.commit()

    write_orderpro_files(migrated_session, TODAY + dt.timedelta(days=3))

    folder = data_folder / "exports" / "orderpro"
    assert (folder / "PendingBills.CSV").read_bytes() == (
        f"{owing.number},{owing.net:.2f},12-Dec-2026,3,1\r\n".encode()
    )
    assert (folder / "CustomerDatas.CSV").read_bytes() == (
        b"2,APEX MEDICALS TOWN\r\n1,CITY HOSPITAL\r\n"
    )


def test_products_are_written_with_stock_price_and_todays_offer(
    migrated_session, data_folder, user, product, add
):
    add("A1", 50)
    product.sales_rate = billing.money("100")
    migrated_session.commit()
    day = dt.timedelta(days=1)
    for bought, ends in ((10, TODAY), (20, TODAY - day)):  # the second is over
        offer = OfferDetails(product.id, bought, 1, TODAY - 5 * day, ends)
        create_offer(migrated_session, user, offer)

    write_orderpro_files(migrated_session, TODAY)

    name = f"{product.name} {product.packing}".strip()
    assert (data_folder / "exports" / "orderpro" / "ProductDatas.CSV").read_bytes() == (
        f"{product.code},{name},50,100.00,10-1\r\n".encode()
    )
