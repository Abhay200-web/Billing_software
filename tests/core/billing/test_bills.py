"""WP07-B2: saving cash and credit bills."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from pharmacy.common.errors import ConfirmationNeeded, InvalidInput, NotAllowed
from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.services import settings
from pharmacy.services.billing.bills import BillRequest, SaleItem, save_bill
from pharmacy.services.masters.customers import (
    CustomerDetails,
    create_customer,
    delete_customer,
)
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import create_batch, edit_batch
from pharmacy.services.stock.posting import Movement, Reason, post

TODAY = dt.date(2026, 12, 12)
FAR = dt.date(2030, 1, 31)


def money(text: str) -> Decimal:
    return Decimal(text)


@pytest.fixture
def add(migrated_session, product):
    """Add a batch with stock. Later calls are newer stock."""
    count = iter(range(1, 28))

    def add_batch(batch_no, stock, rate="100.00", expiry=FAR) -> Batch:
        prices = ProductPrices(
            money("150.00"), money("80.00"), money(rate), money("90")
        )
        day = dt.date(2026, 1, next(count))
        batch = create_batch(migrated_session, product, batch_no, expiry, prices, day)
        post(migrated_session, [Movement(batch, stock)], Reason.PURCHASE, "P1", day)
        migrated_session.commit()
        return batch

    return add_batch


@pytest.fixture
def hospital(migrated_session, user):
    details = CustomerDetails(
        "City Hospital", address_line_1="Main Road", gstin="32ABCDE1234F1Z5"
    )
    return create_customer(migrated_session, user, "1", details)


@pytest.fixture
def save(migrated_session, user, product):
    """Save a bill for the test product; cash unless told otherwise."""

    def run(quantity=1, *, confirmed=False, **changes) -> Bill:
        item = SaleItem(product.id, quantity)
        request = BillRequest(TODAY, True, [item], customer_name="Walk in")
        request = replace(request, **changes)
        return save_bill(
            migrated_session, user, request, confirmed=confirmed, today=TODAY
        )

    return run


def count(session, model) -> int:
    session.rollback()  # see only what was really saved
    return session.scalar(select(func.count()).select_from(model))


def test_cash_bill_takes_stock_oldest_first_and_is_settled(
    migrated_session, product, add, save, logged
):
    first = add("A", 3)
    second = add("B", 10, rate="120.00")
    bill = save(5)
    assert [(x.batch_no, x.quantity, x.rate) for x in bill.lines] == [
        ("A", 3, money("100.00")),
        ("B", 2, money("120.00")),
    ]
    # 3 x 100 + 2 x 120 = 540, plus 2.5% CGST and SGST.
    assert (bill.taxable, bill.cgst, bill.sgst, bill.net) == (
        money("540.00"),
        money("13.50"),
        money("13.50"),
        money("567.00"),
    )
    assert (bill.number, bill.financial_year) == (1, 2026)
    assert (bill.is_settled, bill.amount_received) == (True, money("567.00"))
    assert (first.stock, second.stock, product.stock) == (0, 8, 8)
    sold = migrated_session.scalars(
        select(StockMovement).where(StockMovement.reason == Reason.SALE.value)
    )
    assert sorted((x.change, x.reference) for x in sold) == [(-3, "1"), (-2, "1")]
    assert logged()[-1][1:3] == ("billing", "Save bill")


def test_credit_bill_stays_owed_and_copies_the_customer(
    migrated_session, user, add, save, hospital
):
    add("A", 10)
    cash = save()
    bill = save(2, is_cash=False, customer_id=hospital.id, customer_name="")
    assert (cash.number, bill.number) == (1, 2)  # one series for both (D19)
    assert (bill.is_settled, bill.amount_received) == (False, money("0"))
    assert (bill.customer_name, bill.address_line_1) == ("CITY HOSPITAL", "MAIN ROAD")
    with pytest.raises(NotAllowed, match="used by other records"):
        delete_customer(migrated_session, user, hospital.id)


def test_free_items_leave_stock_but_have_no_value(product, add, save):
    batch = add("A", 10)
    bill = save(items=[SaleItem(product.id, 2, free_quantity=1)])
    assert (bill.lines[0].free_quantity, bill.taxable) == (1, money("200.00"))
    assert batch.stock == 7


def test_two_items_of_one_product_share_the_stock(product, add, save):
    add("A", 3)
    add("B", 10)
    bill = save(items=[SaleItem(product.id, 2), SaleItem(product.id, 2)])
    assert [(x.batch_no, x.quantity) for x in bill.lines] == [
        ("A", 2),
        ("A", 1),
        ("B", 1),
    ]


def test_refused_bill_saves_nothing_and_keeps_the_number(
    migrated_session, product, add, save
):
    batch = add("A", 3)
    with pytest.raises(InvalidInput, match="Only 1 of"):
        save(items=[SaleItem(product.id, 2), SaleItem(product.id, 2)])
    assert count(migrated_session, Bill) == 0
    assert count(migrated_session, BillLine) == 0
    assert count(migrated_session, Counter) == 0
    migrated_session.refresh(batch)
    assert batch.stock == 3
    assert save().number == 1


def test_short_expiry_must_be_confirmed(migrated_session, add, save):
    batch = add("A", 5, expiry=TODAY + dt.timedelta(days=60))
    with pytest.raises(ConfirmationNeeded, match="Short expiry"):
        save()
    assert count(migrated_session, Bill) == 0
    migrated_session.refresh(batch)
    assert batch.stock == 5
    assert save(confirmed=True).number == 1


def test_expiry_within_the_urgent_days_is_named_so(add, save):
    add("A", 5, expiry=TODAY + dt.timedelta(days=10))
    with pytest.raises(ConfirmationNeeded, match="very soon"):
        save()


def test_back_dated_bill_cannot_sell_an_expired_batch(add, save):
    add("A", 5, expiry=TODAY - dt.timedelta(days=1))
    with pytest.raises(InvalidInput, match="Only 0 of"):
        save(bill_date=TODAY - dt.timedelta(days=30))


def test_credit_limit_warns_but_can_be_passed(migrated_session, user, add, save):
    add("A", 10)
    customer = create_customer(
        migrated_session, user, "2", CustomerDetails("Clinic", credit_limit="200")
    )
    credit = {"is_cash": False, "customer_id": customer.id}
    save(**credit)  # owes 105
    with pytest.raises(ConfirmationNeeded, match="owe Rs 210.00"):
        save(**credit)
    assert save(confirmed=True, **credit).number == 2


def test_bill_is_unchanged_when_the_batch_is_edited(migrated_session, user, add, save):
    batch = add("A", 5)
    bill = save()
    edit_batch(
        migrated_session,
        user,
        batch.id,
        "CHANGED",
        dt.date(2031, 1, 31),
        ProductPrices(*[money("999.00")] * 4),
    )
    migrated_session.expire_all()
    [line] = migrated_session.get(Bill, bill.id).lines
    assert (line.batch_no, line.expiry_date, line.mrp, line.rate) == (
        "A",
        FAR,
        money("150.00"),
        money("100.00"),
    )


def test_kfc_flag_only_when_cess_is_on(migrated_session, user, add, save, hospital):
    add("A", 10)
    assert save().kfc_flag is False
    settings.update_settings(migrated_session, user, {"cess_flag": True})
    assert save().kfc_flag is True  # no GSTIN
    assert save(customer_id=hospital.id).kfc_flag is False


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"items": []}, "at least one item"),
        ({"is_cash": False}, "Choose a customer"),
        ({"customer_name": " "}, "customer name"),
        ({"bill_discount": Decimal(1000)}, "more than the bill"),
    ],
)
def test_wrong_bill_is_refused(migrated_session, add, save, changes, message):
    add("A", 5)
    with pytest.raises(InvalidInput, match=message):
        save(**changes)
    assert count(migrated_session, Bill) == 0
