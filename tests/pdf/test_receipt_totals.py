"""WP16-T1: the totals read back from a receipt PDF match the database (FR-PDF-05)."""

import re
from decimal import Decimal
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy.orm import Session

from pharmacy.common.rupees import rupees_in_words
from pharmacy.db.models.receipts import Receipt
from pharmacy.pdf.receipt import build_receipt_pdf
from pharmacy.services.receipts.receipts import (
    ReceiptRequest,
    cancel_receipt,
    save_receipt,
)
from tests.pdf import test_receipt as shared

user, company, details, product = (
    shared.user,
    shared.company,
    shared.details,
    shared.product,
)
add, hospital, save = shared.add, shared.hospital, shared.save
D = Decimal
BILL_ROW = re.compile(
    r"^(\d+) (\d{4})-\d{4} \d\d-\d\d-\d{4} (\d+\.\d\d)$", re.MULTILINE
)
TOTAL = re.compile(r"^Total received: Rs (\d+\.\d\d)$", re.MULTILINE)


def check_against_database(engine, receipt_id: int, user) -> Decimal:
    """Compare a PDF with what a new session reads; return the total printed."""
    with Session(engine) as reader:
        content = build_receipt_pdf(reader, receipt_id, user)
        receipt = reader.get(Receipt, receipt_id)
        saved_rows = [
            (part.bill.number, part.bill.financial_year, part.amount)
            for part in receipt.bills
        ]
        amount = receipt.amount
    pages = PdfReader(BytesIO(content)).pages
    text = "\n".join(page.extract_text() for page in pages)
    printed_rows = [
        (int(number), int(year), D(paid))
        for number, year, paid in BILL_ROW.findall(text)
    ]
    assert printed_rows == saved_rows
    assert [D(total) for total in TOTAL.findall(text)] == [amount]
    assert sum(paid for _, _, paid in printed_rows) == amount
    # Long words may wrap, so compare with the line breaks taken out.
    assert rupees_in_words(amount) in " ".join(text.split())
    return amount


@pytest.fixture
def receive(migrated_session, user, hospital):
    def run(amount) -> int:
        request = ReceiptRequest(shared.TODAY, hospital.id, D(amount))
        return save_receipt(migrated_session, user, request).id

    return run


def test_part_payments_each_show_only_their_own_money(
    migrated_session, migrated_engine, user, hospital, add, save, receive
):
    add("PART", 200)
    save(1, is_cash=False, customer_id=hospital.id)
    save(2, is_cash=False, customer_id=hospital.id)
    first = receive("0.01")
    second = receive("125.49")
    last = receive("189.50")  # everything left of Rs 315
    printed = [
        check_against_database(migrated_engine, receipt_id, user)
        for receipt_id in (first, second, last)
    ]
    assert printed == [D("0.01"), D("125.49"), D("189.50")]
    # A later cancellation does not change what another receipt shows.
    cancel_receipt(migrated_session, user, second)
    assert check_against_database(migrated_engine, last, user) == D("189.50")
    assert check_against_database(migrated_engine, second, user) == D("125.49")


@pytest.mark.parametrize("bills", [1, 75])
def test_totals_match_over_one_and_many_pages(
    migrated_engine, user, hospital, add, save, receive, bills
):
    add("PAGES", 150)
    for _ in range(bills):
        save(1, is_cash=False, customer_id=hospital.id)
    amount = D(105) * bills
    assert check_against_database(migrated_engine, receive(amount), user) == amount
