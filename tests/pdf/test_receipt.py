"""WP16-B1: saved payment allocations appear unchanged in A4 receipts."""

import datetime as dt
from decimal import Decimal
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import event

from pharmacy.common.errors import NotFound
from pharmacy.db.models.settings import Setting
from pharmacy.pdf.receipt import build_receipt_pdf
from pharmacy.services.receipts.receipts import (
    ReceiptMode,
    ReceiptRequest,
    cancel_receipt,
    save_receipt,
)
from tests.core import conftest as core
from tests.core.billing import conftest as billing

user, company, details, product = core.user, core.company, core.details, core.product
add, hospital, save = billing.add, billing.hospital, billing.save
TODAY = billing.TODAY
PRINTED = dt.datetime(2026, 12, 16, 10, 30, 45)


@pytest.fixture
def paid(migrated_session, user, hospital, add, save):
    add("PDF", 200)
    older = save(1, is_cash=False, customer_id=hospital.id)
    newer = save(2, is_cash=False, customer_id=hospital.id)
    return older, newer


@pytest.mark.parametrize("mode", list(ReceiptMode))
def test_receipt_fields_saved_allocations_and_no_database_writes(
    migrated_session, migrated_engine, user, hospital, paid, mode, tmp_path
):
    cheque = (
        {}
        if mode is ReceiptMode.CASH
        else {
            "cheque_number": "000123",
            "cheque_date": TODAY,
            "bank_name": "SAMPLE BANK",
        }
    )
    receipt = save_receipt(
        migrated_session,
        user,
        ReceiptRequest(TODAY, hospital.id, Decimal("125.50"), mode=mode, **cheque),
    )
    for key, value in {
        "shop_name": "Sample & Shop <Test>",
        "address_line_1": "Sample Road",
        "address_line_2": "Sample Town",
        "address_line_3": "Sample District",
        "gstin": "SAMPLE-GSTIN",
        "drug_licence_1": "SAMPLE-DL-1",
        "drug_licence_2": "SAMPLE-DL-2",
    }.items():
        migrated_session.merge(Setting(key=key, value=value))
    migrated_session.commit()
    statements = []

    def record(connection, cursor, statement, parameters, context, many):
        statements.append(statement.lstrip().split()[0].upper())

    event.listen(migrated_engine, "before_cursor_execute", record)
    try:
        content = build_receipt_pdf(
            migrated_session,
            receipt.id,
            user,
            printed_at=PRINTED,
            footer="Sample footer <approved> & text",
        )
    finally:
        event.remove(migrated_engine, "before_cursor_execute", record)
    assert not {"INSERT", "UPDATE", "DELETE"}.intersection(statements)
    assert content.startswith(b"%PDF-")
    (tmp_path / "receipt.pdf").write_bytes(content)
    reader = PdfReader(BytesIO(content))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert float(page.mediabox.width) == pytest.approx(595.28, abs=0.1)
    assert float(page.mediabox.height) == pytest.approx(841.89, abs=0.1)
    text = page.extract_text()
    for value in (
        "Sample & Shop <Test>",
        "Sample Road",
        "Sample Town",
        "Sample District",
        "SAMPLE-GSTIN",
        "SAMPLE-DL-1",
        "SAMPLE-DL-2",
        "RECEIPT",
        f"Receipt #{receipt.number}",
        "2026-2027",
        "12-12-2026",
        hospital.name,
        mode.value.upper(),
        "105.00",
        "20.50",
        "125.50",
        "Rupees One Hundred Twenty Five and Fifty Paise Only",
        "Printed by: cashier",
        "16-12-2026 10:30:45",
        "Sample footer <approved> & text",
        "Page 1",
    ):
        assert value in text
    assert [(part.bill_id, part.amount) for part in receipt.bills] == [
        (paid[0].id, Decimal("105.00")),
        (paid[1].id, Decimal("20.50")),
    ]
    if mode is ReceiptMode.CASH:
        assert "Cheque number:" not in text
        assert "DD number:" not in text
        assert "Bank:" not in text
    else:
        label = "DD" if mode is ReceiptMode.DD else "Cheque"
        assert f"{label} number: 000123" in text
        assert f"{label} date: 12-12-2026" in text
        assert "Bank: SAMPLE BANK" in text


def test_cancelled_receipt_keeps_original_allocation(
    migrated_session, user, hospital, paid
):
    receipt = save_receipt(
        migrated_session, user, ReceiptRequest(TODAY, hospital.id, Decimal("20.00"))
    )
    cancel_receipt(migrated_session, user, receipt.id)
    text = (
        PdfReader(BytesIO(build_receipt_pdf(migrated_session, receipt.id, user)))
        .pages[0]
        .extract_text()
    )
    assert "CANCELLED" in text
    assert "20.00" in text
    assert paid[0].amount_received == Decimal("0.00")


def test_missing_receipt_has_plain_error(migrated_session, user):
    with pytest.raises(NotFound, match="The receipt was not found"):
        build_receipt_pdf(migrated_session, -1, user)


def test_many_allocations_repeat_headings_and_cancelled_status(
    migrated_session, user, hospital, add, save, tmp_path
):
    add("MANY", 150)
    for _ in range(75):
        save(1, is_cash=False, customer_id=hospital.id)
    receipt = save_receipt(
        migrated_session, user, ReceiptRequest(TODAY, hospital.id, Decimal("7875.00"))
    )
    cancel_receipt(migrated_session, user, receipt.id)
    content = build_receipt_pdf(migrated_session, receipt.id, user, printed_at=PRINTED)
    (tmp_path / "receipt.pdf").write_bytes(content)
    reader = PdfReader(BytesIO(content))
    assert len(reader.pages) > 1
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text()
        assert "CANCELLED" in text
        assert f"Page {number}" in text
        if "Amount paid (Rs)" in text:
            assert "Bill number" in text
    assert (
        sum(page.extract_text().count("Amount paid (Rs)") for page in reader.pages) > 1
    )
    assert "7875.00" in "\n".join(page.extract_text() for page in reader.pages)
