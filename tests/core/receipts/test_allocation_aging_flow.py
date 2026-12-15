"""WP09-T1: oldest-first payments and aging of the remaining debt."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.receipts import Receipt
from pharmacy.services.receipts.outstanding import customer_ledger, outstanding
from pharmacy.services.receipts.receipts import (
    ReceiptRequest,
    amount_owed,
    cancel_receipt,
    save_receipt,
    unpaid_bills,
)
from tests.core.billing.conftest import TODAY

D = Decimal


def test_120_pays_old_100_bill_then_20_of_new_50_bill(
    migrated_session, migrated_engine, user, add, save, hospital
):
    add("ALLOCATION", 10)
    # Save the newer bill first so row order cannot substitute for bill date.
    newer_day = TODAY - dt.timedelta(days=40)
    older_day = TODAY - dt.timedelta(days=91)
    newer = save(
        1,
        is_cash=False,
        customer_id=hospital.id,
        bill_date=newer_day,
        bill_discount=D("55.00"),
    )
    older = save(
        1,
        is_cash=False,
        customer_id=hospital.id,
        bill_date=older_day,
        bill_discount=D("5.00"),
    )
    older_id, newer_id, customer_id = older.id, newer.id, hospital.id
    assert (older.net, newer.net) == (D("100.00"), D("50.00"))
    receipt_id = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("120.00")),
    ).id
    with Session(migrated_engine) as reader:
        receipt = reader.get(Receipt, receipt_id)
        assert {part.bill_id: part.amount for part in receipt.bills} == {
            older_id: D("100.00"),
            newer_id: D("20.00"),
        }
        assert reader.get(Bill, older_id).is_settled
        assert not reader.get(Bill, newer_id).is_settled
        assert [bill.id for bill in unpaid_bills(reader, customer_id)] == [newer_id]
        assert amount_owed(reader, customer_id) == D("30.00")
        [due] = outstanding(reader, TODAY, customer_id=customer_id)
        assert due.aging == (D(0), D("30.00"), D(0), D(0))
        assert due.total == D("30.00")
        assert customer_ledger(reader, customer_id, older_day, TODAY).balance == D(
            "30.00"
        )

    cancel_receipt(migrated_session, user, receipt_id)
    with Session(migrated_engine) as reader:
        [due] = outstanding(reader, TODAY, customer_id=customer_id)
        assert due.aging == (D(0), D("50.00"), D(0), D("100.00"))
        assert due.total == amount_owed(reader, customer_id) == D("150.00")
        assert [bill.id for bill in due.bills] == [older_id, newer_id]
        assert customer_ledger(reader, customer_id, older_day, TODAY).balance == D(
            "150.00"
        )


@pytest.mark.parametrize(
    ("age", "bucket"),
    [(0, 0), (35, 0), (36, 1), (40, 1), (60, 1), (61, 2), (90, 2), (91, 3)],
)
def test_partial_payment_and_cancel_keep_remaining_debt_in_correct_age_bucket(
    migrated_session, migrated_engine, user, add, save, hospital, age, bucket
):
    add("AGING", 10)
    bill_day = TODAY - dt.timedelta(days=age)
    bill = save(
        1,
        is_cash=False,
        customer_id=hospital.id,
        bill_date=bill_day,
        bill_discount=D("5.00"),
    )
    bill_id, customer_id = bill.id, hospital.id
    receipt_id = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("20.00")),
    ).id
    for remaining, cancel in [(D("80.00"), False), (D("100.00"), True)]:
        if cancel:
            cancel_receipt(migrated_session, user, receipt_id)
        with Session(migrated_engine) as reader:
            [due] = outstanding(reader, TODAY, customer_id=customer_id)
            expected = [D(0)] * 4
            expected[bucket] = remaining
            assert due.aging == tuple(expected)
            assert [row.id for row in due.bills] == [bill_id]
            assert due.total == sum(due.aging, D(0)) == remaining
            assert amount_owed(reader, customer_id) == remaining
            assert (
                customer_ledger(reader, customer_id, bill_day, TODAY).balance
                == remaining
            )


def test_remaining_debt_moves_to_next_bucket_as_bill_ages(
    migrated_session, user, add, save, hospital
):
    add("AGING-MOVE", 10)
    bill = save(1, is_cash=False, customer_id=hospital.id, bill_discount=D("5.00"))
    save_receipt(migrated_session, user, ReceiptRequest(TODAY, hospital.id, D("20.00")))
    for days, bucket in [(35, 0), (36, 1), (60, 1), (61, 2), (90, 2), (91, 3)]:
        [due] = outstanding(
            migrated_session, TODAY + dt.timedelta(days=days), customer_id=hospital.id
        )
        expected = [D(0)] * 4
        expected[bucket] = D("80.00")
        assert due.aging == tuple(expected)
        assert due.total == amount_owed(migrated_session, hospital.id) == D("80.00")
        assert bill.net == D("100.00")
        assert bill.amount_received == D("20.00")
