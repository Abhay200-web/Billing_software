"""WP09-B1: receipt entry and cancel."""

import datetime as dt
from dataclasses import replace

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.receipts import Receipt
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.receipts.receipts import (
    ReceiptMode,
    ReceiptRequest,
    amount_owed,
    cancel_receipt,
    save_receipt,
    unpaid_bills,
)
from tests.core.billing.conftest import TODAY, money


@pytest.fixture
def bills(add, save, hospital):
    """Three credit bills of Rs 105, 210 and 315, saved newest date first."""
    add("A", 100)
    credit = {"is_cash": False, "customer_id": hospital.id}
    third = save(3, **credit)
    second = save(2, bill_date=TODAY - dt.timedelta(days=1), **credit)
    first = save(1, bill_date=TODAY - dt.timedelta(days=2), **credit)
    return [first, second, third]


@pytest.fixture
def receive(migrated_session, user, hospital):
    def run(amount, **changes) -> Receipt:
        request = ReceiptRequest(TODAY, hospital.id, money(amount))
        return save_receipt(migrated_session, user, replace(request, **changes))

    return run


def paid(session, bills) -> list[tuple[str, bool]]:
    session.rollback()  # see only what was really saved
    return [(str(bill.amount_received), bill.is_settled) for bill in bills]


def test_pays_the_oldest_bill_first(migrated_session, bills, receive, logged):
    receipt = receive("200.00")
    assert paid(migrated_session, bills) == [
        ("105.00", True),
        ("95.00", False),
        ("0.00", False),
    ]
    assert [(part.bill_id, part.amount) for part in receipt.bills] == [
        (bills[0].id, money("105.00")),
        (bills[1].id, money("95.00")),
    ]
    assert logged()[-1][1:3] == ("receipts", "Save receipt")


def test_a_later_receipt_continues_where_the_last_stopped(
    migrated_session, bills, receive, hospital
):
    receive("200.00")
    second = receive("430.00")
    assert second.number == 2
    assert [part.amount for part in second.bills] == [money("115.00"), money("315.00")]
    assert unpaid_bills(migrated_session, hospital.id) == []
    assert amount_owed(migrated_session, hospital.id) == money("0.00")


def test_more_than_owed_is_refused_and_nothing_is_saved(
    migrated_session, bills, receive
):
    with pytest.raises(InvalidInput, match="owes Rs 630.00"):
        receive("630.01")
    assert paid(migrated_session, bills) == [("0.00", False)] * 3
    assert list(migrated_session.scalars(select(Receipt))) == []
    assert receive("10.00").number == 1  # the number was not used up


def test_cash_and_cancelled_bills_are_not_paid(
    migrated_session, user, bills, receive, save, hospital
):
    save(1, customer_id=hospital.id)  # a cash bill
    cancel_bill(migrated_session, user, bills[0].id)
    assert amount_owed(migrated_session, hospital.id) == money("525.00")
    assert receive("1.00").bills[0].bill_id == bills[1].id


def test_cancel_puts_the_money_back(migrated_session, user, bills, receive, logged):
    first = receive("200.00")
    receive("50.00")
    assert cancel_receipt(migrated_session, user, first.id).is_cancelled
    assert paid(migrated_session, bills) == [
        ("0.00", False),
        ("50.00", False),
        ("0.00", False),
    ]
    assert logged()[-1][1:3] == ("receipts", "Cancel receipt")
    with pytest.raises(NotAllowed, match="already cancelled"):
        cancel_receipt(migrated_session, user, first.id)
    assert receive("1.00").number == 3


def test_cheque_counts_as_paid_and_charges_are_only_noted(
    migrated_session, bills, receive
):
    receipt = receive(
        "105.00",
        mode=ReceiptMode.CHEQUE,
        cheque_number="000123",
        cheque_date=TODAY + dt.timedelta(days=30),
        bank_name="State Bank",
        bank_charges=money("25.00"),
    )
    assert (receipt.bank_name, receipt.bank_charges) == ("STATE BANK", money("25.00"))
    assert paid(migrated_session, bills)[:2] == [("105.00", True), ("0.00", False)]


@pytest.mark.parametrize(
    ("amount", "changes", "message"),
    [
        ("0.00", {}, "more than 0"),
        ("1.005", {}, "2 decimals"),
        ("1.00", {"mode": "upi"}, "cash, cheque or DD"),
        ("1.00", {"mode": ReceiptMode.DD}, "date on the cheque or DD"),
        ("1.00", {"cheque_number": "1"}, "no cheque or DD details"),
        ("1.00", {"bank_charges": money("-1.00")}, "bank charges"),
    ],
)
def test_wrong_details_are_refused(bills, receive, amount, changes, message):
    with pytest.raises(InvalidInput, match=message):
        receive(amount, **changes)
