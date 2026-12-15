"""WP13-B2: the day book and the transfer check."""

import datetime as dt
from decimal import Decimal

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.accounts import transfer_check, transfer_check_table
from pharmacy.reports.daybook import daybook, daybook_table
from pharmacy.services.accounts.transfer import transfer_accounts
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.purchase.entry import save_purchase
from pharmacy.services.purchase.payments import (
    PaymentPart,
    PaymentRequest,
    save_payment,
)
from pharmacy.services.receipts.receipts import ReceiptMode
from pharmacy.services.settings import get_text, update_settings
from tests.core.billing.conftest import TODAY

DAY = dt.timedelta(days=1)
D = Decimal


def test_day_book_carries_cash_forward_day_by_day(
    migrated_session, user, bills, receive, save, purchase_request
):
    update_settings(migrated_session, user, {"cash_opening_balance": "1000"})
    save(2, bill_date=TODAY - DAY)  # cash sale Rs 210 yesterday
    receive("50.00", receipt_date=TODAY - DAY)  # cash receipt Rs 50 yesterday
    save(1)  # cash sale Rs 105 today
    receive("40.00")  # cash receipt today
    receive("30.00", mode=ReceiptMode.CHEQUE, cheque_date=TODAY)  # not cash
    purchase = save_purchase(migrated_session, user, purchase_request)
    request = PaymentRequest(
        TODAY, purchase.supplier_id, D(100), [PaymentPart(purchase.id, D(100))]
    )
    save_payment(migrated_session, user, request)

    yesterday = daybook(migrated_session, TODAY - DAY)
    today = daybook(migrated_session, TODAY)

    assert yesterday.opening == D("1000.00")
    first = yesterday.received[0]
    assert (first.description, first.amount) == ("CASH SALES", D("210.00"))
    assert yesterday.closing == D("1260.00")
    assert today.opening == yesterday.closing
    assert [line.amount for line in today.received] == [D("105.00"), D("40.00")]
    assert [line.amount for line in today.paid] == [D("100.00")]
    assert today.closing == D("1305.00")  # 1260 + 105 + 40 - 100
    rows = daybook_table(today).rows
    assert rows[-1] == ("CLOSING CASH BALANCE", D("1305.00"), None)


def test_cancelled_sales_are_not_in_the_day_book(migrated_session, user, add, save):
    add("A", 100)
    cancel_bill(migrated_session, user, save(2).id)

    book = daybook(migrated_session, TODAY)

    assert (book.received, book.closing) == ([], D("0.00"))


def test_the_cash_opening_balance_is_checked(migrated_session, user):
    update_settings(migrated_session, user, {"cash_opening_balance": " -25.5 "})
    assert get_text(migrated_session, "cash_opening_balance") == "-25.50"
    with pytest.raises(InvalidInput):
        update_settings(migrated_session, user, {"cash_opening_balance": "lots"})


def test_check_shows_a_day_that_was_changed_after_the_transfer(
    migrated_session, user, bills, save
):
    save(2)  # cash Rs 210 today; credit bills Rs 630 on three days
    yesterday = TODAY - DAY

    before = transfer_check(migrated_session, TODAY - 2 * DAY, TODAY)
    assert [check.differs for check in before] == [True, True, True]  # not posted

    transfer_accounts(migrated_session, user, TODAY)
    after = transfer_check(migrated_session, TODAY - 2 * DAY, TODAY)
    assert [check.differs for check in after] == [False, False, False]
    assert (after[-1].bill_cash, after[-1].posted_cash) == (D("210.00"), D("210.00"))
    assert (after[1].day, after[1].bill_credit) == (yesterday, D("210.00"))

    cancel_bill(migrated_session, user, bills[1].id)  # yesterday's credit bill
    changed = transfer_check(migrated_session, TODAY - 2 * DAY, TODAY)
    assert [check.differs for check in changed] == [False, True, False]
    assert changed[1].posted_credit == D("210.00") and changed[1].bill_credit == 0
    marks = [row[-1] for row in transfer_check_table(changed).rows]
    assert marks == ["", "DIFFERENT", ""]
