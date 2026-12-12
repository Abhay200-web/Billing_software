"""WP07-B3: editing and cancelling saved bills."""

import datetime as dt

import pytest
from sqlalchemy import select

from pharmacy.common.errors import ConfirmationNeeded, InvalidInput, NotAllowed
from pharmacy.db.models.billing import Bill, BillEditAudit
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.billing.bills import (
    BillRequest,
    SaleItem,
    cancel_bill,
    edit_bill,
)
from pharmacy.services.masters.customers import CustomerDetails, create_customer
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock.batches import edit_batch
from tests.core.billing.conftest import FAR, TODAY, money


@pytest.fixture
def edit(migrated_session, user, product):
    """Edit a bill to hold this many of the test product; cash unless told."""

    def run(bill, quantity, *, today=TODAY, confirmed=False, **changes) -> Bill:
        values = {"bill_date": TODAY, "is_cash": True, "customer_name": "Walk in"}
        values |= changes
        items = [SaleItem(product.id, quantity)]
        request = BillRequest(items=items, **values)
        return edit_bill(
            migrated_session,
            user,
            bill.id,
            request,
            confirmed=confirmed,
            today=today,
        )

    return run


def audits(session) -> list[BillEditAudit]:
    session.rollback()  # see only what was really saved
    return list(session.scalars(select(BillEditAudit).order_by(BillEditAudit.id)))


def history(session) -> int:
    """The net change that sales have made to the stock."""
    changes = select(StockMovement.change).where(StockMovement.reason == "Sale")
    return sum(session.scalars(changes))


def test_edit_keeps_the_old_bill_and_corrects_the_stock(
    migrated_session, user, product, add, save, edit, logged
):
    batch = add("A", 100)
    bill = save(10)
    changed = edit(bill, 8)
    assert (changed.id, changed.number, changed.net) == (bill.id, 1, money("840.00"))
    assert [x.quantity for x in changed.lines] == [8]
    assert (batch.stock, product.stock, history(migrated_session)) == (92, 92, -8)
    assert logged()[-1][1:3] == ("billing", "Edit bill")
    [old] = audits(migrated_session)
    assert (old.bill_id, old.number, old.net) == (bill.id, 1, money("1050.00"))
    assert old.changed_by_id == user.id
    assert [x.quantity for x in old.lines] == [10]


def test_cancel_returns_the_stock_and_keeps_the_number(
    migrated_session, user, product, add, save, edit, logged
):
    batch = add("A", 10)
    bill = save(4)
    assert cancel_bill(migrated_session, user, bill.id).is_cancelled
    assert (batch.stock, product.stock, history(migrated_session)) == (10, 10, 0)
    assert logged()[-1][1:3] == ("billing", "Cancel bill")
    with pytest.raises(NotAllowed, match="cancelled"):
        cancel_bill(migrated_session, user, bill.id)
    with pytest.raises(NotAllowed, match="cancelled"):
        edit(bill, 1)
    migrated_session.refresh(batch)
    assert batch.stock == 10  # not returned a second time
    assert save().number == 2


def test_bill_with_money_received_cannot_be_changed(
    migrated_session, user, add, save, edit, hospital
):
    add("A", 10)
    bill = save(2, is_cash=False, customer_id=hospital.id, customer_name="")
    bill.amount_received = money("50.00")  # what a receipt will do (WP09)
    migrated_session.commit()
    with pytest.raises(NotAllowed, match="Money has been received"):
        cancel_bill(migrated_session, user, bill.id)
    with pytest.raises(NotAllowed, match="Money has been received"):
        edit(bill, 1)


@pytest.mark.parametrize(
    ("quantity", "changes", "message"),
    [
        (11, {}, "Only 10"),
        (1, {"bill_date": dt.date(2026, 3, 31)}, "financial year"),
    ],
)
def test_refused_edit_changes_nothing(
    migrated_session, add, save, edit, quantity, changes, message
):
    batch = add("A", 10)
    bill = save(4)
    with pytest.raises(InvalidInput, match=message):
        edit(bill, quantity, **changes)
    assert audits(migrated_session) == []
    migrated_session.refresh(batch)
    assert batch.stock == 6
    assert [x.quantity for x in migrated_session.get(Bill, bill.id).lines] == [4]


def test_credit_limit_counts_an_edited_bill_once(
    migrated_session, user, add, save, edit
):
    add("A", 10)
    customer = create_customer(
        migrated_session, user, "2", CustomerDetails("Clinic", credit_limit="220")
    )
    credit = {"is_cash": False, "customer_id": customer.id}
    bill = save(2, **credit)  # owes 210
    assert edit(bill, 2, **credit).net == money("210.00")
    with pytest.raises(ConfirmationNeeded, match="owe Rs 315.00"):
        edit(bill, 3, **credit)
    assert edit(bill, 3, confirmed=True, **credit).net == money("315.00")


def test_edit_keeps_the_rate_and_tax_already_billed(
    migrated_session, user, product, add, save, edit
):
    batch = add("A", 10)
    bill = save(2)
    edit_batch(
        migrated_session,
        user,
        batch.id,
        "A",
        FAR,
        ProductPrices(*[money("999.00")] * 4),
    )
    product.tax.cgst_rate = product.tax.sgst_rate = money("9.00")
    migrated_session.commit()
    [line] = edit(bill, 3).lines
    assert (line.rate, line.cgst_percent) == (money("100.00"), money("2.50"))


def test_goods_already_billed_stay_billable_after_expiry(add, save, edit):
    add("A", 10, expiry=TODAY + dt.timedelta(days=100))
    bill = save(4)
    later = TODAY + dt.timedelta(days=200)
    with pytest.raises(InvalidInput, match="Only 4 of"):
        edit(bill, 5, today=later, confirmed=True)
    [line] = edit(bill, 3, today=later, confirmed=True).lines
    assert (line.batch_no, line.quantity) == ("A", 3)
