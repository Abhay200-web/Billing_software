"""WP09-B3: outstanding, aging, customer ledger and receipt register."""

import datetime as dt

import pytest

from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.receipts.outstanding import (
    customer_ledger,
    outstanding,
    receipt_register,
)
from pharmacy.services.receipts.receipts import (
    ReceiptMode,
    amount_owed,
    cancel_receipt,
)
from tests.core.billing.conftest import TODAY, money

DAY = dt.timedelta(days=1)


@pytest.fixture
def credit_bill(save, hospital):
    """A credit bill of Rs 105 for each unit, so many days old."""

    def run(days_old, quantity=1):
        return save(
            quantity,
            is_cash=False,
            customer_id=hospital.id,
            bill_date=TODAY - days_old * DAY,
        )

    return run


def test_aging_groups_change_after_35_60_and_90_days(
    migrated_session, add, credit_bill, hospital
):
    add("A", 100)
    for days_old, quantity in [(35, 1), (36, 2), (60, 1), (61, 3), (90, 1), (91, 4)]:
        credit_bill(days_old, quantity)

    [due] = outstanding(migrated_session, TODAY)

    assert due.customer.id == hospital.id
    assert due.aging == tuple(map(money, ["105", "315", "420", "420"]))
    assert due.total == sum(due.aging) == amount_owed(migrated_session, hospital.id)
    assert len(due.bills) == 6


def test_outstanding_counts_what_is_still_owed_up_to_the_date(
    migrated_session, user, bills, receive, save
):
    receive("150.00")  # pays the first bill and part of the second
    save(1)  # cash
    cancel_bill(migrated_session, user, bills[2].id)

    [due] = outstanding(migrated_session, TODAY)

    assert [bill.id for bill in due.bills] == [bills[1].id]
    assert due.total == money("165.00")  # 210 less 45
    assert outstanding(migrated_session, TODAY - 2 * DAY) == []
    assert outstanding(migrated_session, TODAY, salesman_id=999) == []


def test_ledger_runs_a_balance_and_carries_it_forward(
    migrated_session, user, bills, receive, save, hospital
):
    receive("200.00")
    cancel_receipt(migrated_session, user, receive("50.00").id)
    save(1, is_cash=True, customer_id=hospital.id)

    ledger = customer_ledger(migrated_session, hospital.id, TODAY, TODAY)

    assert ledger.brought_forward == money("315.00")  # the two older bills
    assert [
        (row.kind, row.billed, row.paid, row.balance) for row in ledger.entries
    ] == [
        ("bill", money("315"), money("0"), money("630")),
        ("bill", money("105"), money("105"), money("630")),
        ("receipt", money("0"), money("200"), money("430")),
    ]
    assert ledger.balance == amount_owed(migrated_session, hospital.id)


def test_receipt_register_filters_and_skips_cancelled(
    migrated_session, user, bills, receive
):
    cash = receive("10.00")
    cheque = receive("20.00", mode=ReceiptMode.CHEQUE, cheque_date=TODAY)
    cancel_receipt(migrated_session, user, receive("30.00").id)
    later = receive("40.00", receipt_date=TODAY + DAY)

    def ids(date_to, **options):
        rows = receipt_register(migrated_session, TODAY, date_to, **options)
        return [receipt.id for receipt in rows]

    assert ids(TODAY) == [cash.id, cheque.id]
    assert ids(TODAY + DAY, mode=ReceiptMode.CASH) == [cash.id, later.id]
