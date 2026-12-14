"""A4 purchase orders: readable snapshots, escaped text and multiple pages."""

import datetime as dt
from io import BytesIO

import pytest
from pypdf import PdfReader

from pharmacy.pdf.purchase_order import build_order_pdf
from pharmacy.services.purchase.orders import (
    OrderPrintData,
    OrderPrintLine,
    OrderStatus,
)


@pytest.mark.parametrize("status", list(OrderStatus))
def test_a4_pdf_has_order_details_and_status_on_each_page(status):
    data = OrderPrintData(
        17,
        2026,
        dt.date(2026, 12, 14),
        "Sample & Company <Medical>",
        "Deliver <this> & next week.\nHandle carefully.",
        status,
        tuple(
            OrderPrintLine(i, f"Test product {i:03d}", "BOX OF 100", i)
            for i in range(1, 101)
        ),
    )
    content = build_order_pdf(data)
    assert content.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(content))
    assert len(reader.pages) > 1
    for page in reader.pages:
        assert float(page.mediabox.width) == pytest.approx(595.28, abs=0.1)
        assert float(page.mediabox.height) == pytest.approx(841.89, abs=0.1)
        assert status.value in page.extract_text()
        assert "Quantity" in page.extract_text()
    text = "\n".join(page.extract_text() for page in reader.pages)
    for expected in (
        "PURCHASE ORDER",
        "Order #17",
        "2026-2027",
        "14-12-2026",
        "Sample & Company <Medical>",
        "Test product 001",
        "Test product 100",
        "Deliver <this> & next week.",
        "Handle carefully.",
    ):
        assert expected in text


def test_pdf_omits_empty_notes_and_wraps_long_names():
    data = OrderPrintData(
        1,
        2026,
        dt.date(2026, 12, 14),
        "Sample company",
        "",
        OrderStatus.OPEN,
        (OrderPrintLine(1, "Long product name " * 3, "Box " * 5, 20),),
    )
    reader = PdfReader(BytesIO(build_order_pdf(data)))
    assert len(reader.pages) == 1
    assert "Notes:" not in reader.pages[0].extract_text()
