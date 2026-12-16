"""A4 receipt bytes for download and printing (WP16-B1, FR-PDF-02/04)."""

from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from pharmacy.common.errors import NotFound
from pharmacy.common.rupees import rupees_in_words
from pharmacy.db.base import local_now
from pharmacy.db.models.receipts import Receipt
from pharmacy.db.models.security import User
from pharmacy.services import settings


def build_receipt_pdf(
    session: Session,
    receipt_id: int,
    user: User,
    *,
    printed_at: datetime | None = None,
    footer: str = "",
) -> bytes:
    """Read saved allocations without changing payments or writing files.

    Pass the current user for the printed-by label. The optional footer lets
    the caller supply shop-approved wording without inventing a shop setting.
    """
    receipt = session.get(Receipt, receipt_id)
    if receipt is None:
        raise NotFound("The receipt was not found.")
    printed_at = local_now() if printed_at is None else printed_at
    output = BytesIO()
    styles = getSampleStyleSheet()

    def paragraph(value: str, style: str = "BodyText") -> Paragraph:
        return Paragraph(escape(value).replace("\n", "<br/>"), styles[style])

    def setting(key: str) -> str:
        return settings.get_text(session, key)

    # ASSUMPTION Q8: first-draft layout uses FR-PDF-02 fields; client approval pending.
    story = [paragraph(setting("shop_name"), "Title")]
    for key in ("address_line_1", "address_line_2", "address_line_3"):
        if value := setting(key):
            story.append(paragraph(value))
    story.append(paragraph(f"GSTIN: {setting('gstin')}"))
    for key in ("drug_licence_1", "drug_licence_2"):
        if value := setting(key):
            story.append(paragraph(f"Drug licence: {value}"))
    story.extend(
        [
            Spacer(1, 5 * mm),
            paragraph("RECEIPT", "Heading1"),
            paragraph(
                f"Receipt #{receipt.number} | Financial year "
                f"{receipt.financial_year}-{receipt.financial_year + 1}"
            ),
            paragraph(f"Date: {receipt.receipt_date:%d-%m-%Y}"),
            paragraph(f"Customer: {receipt.customer.name}"),
            paragraph(f"Payment mode: {receipt.mode.upper()}"),
        ]
    )
    if receipt.is_cancelled:
        story.append(paragraph("CANCELLED", "Heading2"))
    if receipt.mode != "cash":
        label = "DD" if receipt.mode == "dd" else "Cheque"
        story.append(paragraph(f"{label} number: {receipt.cheque_number}"))
        if receipt.cheque_date is not None:
            story.append(paragraph(f"{label} date: {receipt.cheque_date:%d-%m-%Y}"))
        story.append(paragraph(f"Bank: {receipt.bank_name}"))

    rows = [["Bill number", "Financial year", "Bill date", "Amount paid (Rs)"]]
    rows.extend(
        [
            str(part.bill.number),
            f"{part.bill.financial_year}-{part.bill.financial_year + 1}",
            f"{part.bill.bill_date:%d-%m-%Y}",
            f"{part.amount:.2f}",
        ]
        for part in receipt.bills
    )
    table = Table(rows, colWidths=[40 * mm, 45 * mm, 45 * mm, 50 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.extend(
        [
            Spacer(1, 5 * mm),
            table,
            Spacer(1, 5 * mm),
            paragraph(f"Total received: Rs {receipt.amount:.2f}", "Heading2"),
            paragraph(rupees_in_words(receipt.amount)),
            paragraph(f"Printed by: {user.username}"),
            paragraph(f"Printed at: {printed_at:%d-%m-%Y %H:%M:%S}"),
        ]
    )
    if footer:
        story.extend([Spacer(1, 5 * mm), paragraph(footer)])

    def page_footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        status = " | CANCELLED" if receipt.is_cancelled else ""
        canvas.drawString(15 * mm, 10 * mm, f"Receipt #{receipt.number}{status}")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=20 * mm,
        title=f"Receipt {receipt.number}",
    ).build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    return output.getvalue()
