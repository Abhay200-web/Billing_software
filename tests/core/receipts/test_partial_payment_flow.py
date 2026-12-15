"""WP09-T1: a Rs 100 bill, Rs 20 received, and Rs 80 still owing."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.receipts import Receipt
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.receipts.outstanding import (
    customer_ledger,
    outstanding,
    receipt_register,
)
from pharmacy.services.receipts.receipts import (
    ReceiptMode,
    ReceiptRequest,
    amount_owed,
    cancel_receipt,
    save_receipt,
    unpaid_bills,
)
from tests.core.billing.conftest import TODAY

D = Decimal


@pytest.fixture
def hundred_rupee_bill(add, save, hospital):
    add("PAYMENT-EXAMPLE", 10)
    # Existing fixture: Rs 100 plus Rs 5 GST, less Rs 5 bill discount.
    bill = save(1, is_cash=False, customer_id=hospital.id, bill_discount=D("5.00"))
    assert bill.net == D("100.00")
    return bill


@pytest.mark.parametrize("mode", list(ReceiptMode))
def test_twenty_paid_leaves_eighty_due_then_full_payment_and_cancel(
    migrated_session, migrated_engine, user, hundred_rupee_bill, mode
):
    bill_id = hundred_rupee_bill.id
    customer_id = hundred_rupee_bill.customer_id
    stock_history = [row.id for row in migrated_session.scalars(select(StockMovement))]
    details = (
        {}
        if mode is ReceiptMode.CASH
        else {
            "cheque_number": "000123",
            "cheque_date": TODAY,
            "bank_name": "Sample bank",
        }
    )
    receipt = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("20.00"), mode=mode, **details),
    )
    receipt_id = receipt.id
    # A separate session proves the receipt and balance were committed together.
    with Session(migrated_engine) as reader:
        bill = reader.get(Bill, bill_id)
        saved = reader.get(Receipt, receipt_id)
        assert saved.amount == D("20.00")
        assert [(part.bill_id, part.amount) for part in saved.bills] == [
            (bill_id, D("20.00"))
        ]
        assert bill.net == D("100.00")
        assert bill.amount_received == D("20.00")
        assert not bill.is_settled
        assert amount_owed(reader, customer_id) == D("80.00")
        assert [row.id for row in unpaid_bills(reader, customer_id)] == [bill_id]
        due = outstanding(reader, TODAY, customer_id=customer_id)[0]
        assert due.total == D("80.00")
        assert due.aging == (D("80.00"), D(0), D(0), D(0))
        ledger = customer_ledger(reader, customer_id, TODAY, TODAY)
        assert ledger.balance == D("80.00")
        assert [(row.kind, row.paid, row.balance) for row in ledger.entries] == [
            ("bill", D(0), D("100.00")),
            ("receipt", D("20.00"), D("80.00")),
        ]

    remainder = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("80.00")),
    )
    assert amount_owed(migrated_session, customer_id) == D(0)
    assert hundred_rupee_bill.is_settled
    assert outstanding(migrated_session, TODAY, customer_id=customer_id) == []

    cancel_receipt(migrated_session, user, receipt_id)
    assert amount_owed(migrated_session, customer_id) == D("20.00")
    assert not hundred_rupee_bill.is_settled
    assert [row.id for row in receipt_register(migrated_session, TODAY, TODAY)] == [
        remainder.id
    ]
    assert customer_ledger(migrated_session, customer_id, TODAY, TODAY).balance == D(
        "20.00"
    )

    cancel_receipt(migrated_session, user, remainder.id)
    assert amount_owed(migrated_session, customer_id) == D("100.00")
    assert hundred_rupee_bill.amount_received == D(0)
    assert [
        row.id for row in migrated_session.scalars(select(StockMovement))
    ] == stock_history


def test_cannot_receive_more_than_remaining_eighty(
    migrated_session, user, hundred_rupee_bill
):
    customer_id = hundred_rupee_bill.customer_id
    first = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("20.00")),
    )
    with pytest.raises(InvalidInput, match="owes Rs 80.00"):
        save_receipt(
            migrated_session,
            user,
            ReceiptRequest(TODAY, customer_id, D("80.01")),
        )
    assert amount_owed(migrated_session, customer_id) == D("80.00")
    assert [row.id for row in receipt_register(migrated_session, TODAY, TODAY)] == [
        first.id
    ]
    last = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, customer_id, D("80.00")),
    )
    assert last.number == first.number + 1
    assert amount_owed(migrated_session, customer_id) == D(0)
