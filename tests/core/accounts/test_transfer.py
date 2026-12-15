"""WP13-B1: the accounts transfer."""

import datetime as dt
from collections import defaultdict
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.accounts import LedgerEntry
from pharmacy.reports.accounts import transfer_table, write_transfer
from pharmacy.services.accounts.transfer import last_transfer_date, transfer_accounts
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.purchase.entry import save_purchase
from pharmacy.services.receipts.cheques import set_cleared_date
from pharmacy.services.receipts.receipts import ReceiptMode, cancel_receipt
from pharmacy.services.settings import update_settings
from tests.core.billing.conftest import TODAY

UP_TO = dt.date(2026, 12, 13)  # the day of the purchase
CASH, BANK, SALES, PURCHASE = "1110001", "1111007", "1304001", "1302000"


def entries(session):
    session.rollback()  # see only what was really saved
    return list(session.scalars(select(LedgerEntry).order_by(LedgerEntry.id)))


def totals(table):
    debit = sum(row[2] for row in table.rows)
    credit = sum(row[3] for row in table.rows)
    return debit, credit


@pytest.fixture
def shop(migrated_session, user, bills, receive, save, purchase_request, tax_accounts):
    """Three credit bills (Rs 105, 210, 315), a cash bill of Rs 210, a cash
    receipt of Rs 50, a cheque of Rs 70 and a purchase of Rs 233."""
    save(2)  # cash bill
    cash = receive("50.00")
    cheque = receive("70.00", mode=ReceiptMode.CHEQUE, cheque_date=TODAY)
    purchase = save_purchase(migrated_session, user, purchase_request)
    return {"bills": bills, "cash": cash, "cheque": cheque, "purchase": purchase}


def test_transfer_posts_everything_and_debits_equal_credits(
    migrated_session, user, shop, hospital, supplier, logged
):
    transfer = transfer_accounts(migrated_session, user, UP_TO)

    by_source = defaultdict(list)
    for entry in entries(migrated_session):
        by_source[entry.source].append(entry)
    assert [e.amount for e in by_source["bill"]] == [105, 210, 315]
    assert {(e.debit_code, e.credit_code) for e in by_source["bill"]} == {
        (hospital.code, SALES)
    }
    cash_day = by_source["cash_day"][0]
    assert (cash_day.debit_code, cash_day.credit_code) == (CASH, SALES)
    assert (cash_day.amount, cash_day.entry_date) == (210, TODAY)
    assert [(e.debit_code, e.credit_code, e.amount) for e in by_source["receipt"]] == [
        (CASH, hospital.code, 50),
        (BANK, hospital.code, 70),
    ]
    # Every part of the purchase is owed to the supplier ("1109" + its code).
    parts = by_source["purchase"]
    assert {e.credit_code for e in parts} == {"1109" + supplier.code}
    assert sum(e.amount for e in parts) == Decimal("233.00")
    assert parts[0].debit_code == PURCHASE

    debit, credit = totals(transfer_table(migrated_session, transfer.id))
    assert debit == credit == sum(e.amount for e in entries(migrated_session))
    assert logged()[-1][1:3] == ("accounts", "Accounts transfer")
    assert last_transfer_date(migrated_session) == UP_TO


def test_a_cheque_is_posted_on_the_day_the_bank_paid(
    migrated_session, user, bills, receive
):
    cheque = receive("70.00", mode=ReceiptMode.CHEQUE, cheque_date=TODAY)
    set_cleared_date(migrated_session, user, cheque.id, TODAY + dt.timedelta(days=3))

    transfer_accounts(migrated_session, user, TODAY)

    [receipt] = [e for e in entries(migrated_session) if e.source == "receipt"]
    assert receipt.entry_date == TODAY + dt.timedelta(days=3)


def test_a_second_transfer_posts_only_what_is_new(
    migrated_session, user, shop, receive
):
    transfer_accounts(migrated_session, user, UP_TO)
    posted = len(entries(migrated_session))

    with pytest.raises(InvalidInput, match="nothing new"):
        transfer_accounts(migrated_session, user, UP_TO)

    receive("30.00")
    second = transfer_accounts(migrated_session, user, UP_TO)
    assert [e.amount for e in second.entries] == [30]
    assert len(entries(migrated_session)) == posted + 1


def test_documents_after_the_date_and_cancelled_ones_are_left_out(
    migrated_session, user, bills, receive
):
    cancel_bill(migrated_session, user, bills[0].id)
    cancel_receipt(migrated_session, user, receive("40.00").id)
    receive("60.00", receipt_date=TODAY + dt.timedelta(days=1))

    transfer_accounts(migrated_session, user, TODAY)

    assert [e.amount for e in entries(migrated_session)] == [210, 315]


def test_a_missing_ledger_code_saves_nothing(migrated_session, user, bills):
    update_settings(migrated_session, user, {"ledger_sales": ""})

    with pytest.raises(InvalidInput, match="sales"):
        transfer_accounts(migrated_session, user, TODAY)

    assert entries(migrated_session) == []
    assert last_transfer_date(migrated_session) is None


def test_the_file_has_a_debit_and_a_credit_row_for_each_entry(
    migrated_session, user, shop, hospital, tmp_path
):
    transfer = transfer_accounts(migrated_session, user, UP_TO)

    path = write_transfer(migrated_session, transfer.id, tmp_path / "transfer.csv")

    lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "Date,Account code,Debit,Credit,Narration"
    assert len(lines) == 1 + 2 * len(transfer.entries)
    assert lines[1].split(",")[1:4] == [
        hospital.code,
        "105.00",
        "0.00",
    ]
