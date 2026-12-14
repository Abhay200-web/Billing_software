"""A4 purchase-order PDF from saved print data (WP06-B4)."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pharmacy.services.purchase.orders import OrderPrintData


def build_order_pdf(data: OrderPrintData) -> bytes:
    """Return PDF bytes for preview/export; writes no files or database rows."""
    output = BytesIO()
    styles = getSampleStyleSheet()

    def paragraph(value: str) -> Paragraph:
        return Paragraph(escape(value).replace("\n", "<br/>"), styles["BodyText"])

    heading = [
        Paragraph("PURCHASE ORDER", styles["Title"]),
        paragraph(
            f"Order #{data.number} | Financial year {data.financial_year}-{data.financial_year + 1}"
        ),
        paragraph(f"Date: {data.order_date:%d-%m-%Y} | Status: {data.status.value}"),
        paragraph(f"To: {data.company_name}"),
        Spacer(1, 5 * mm),
    ]
    rows = [["No.", "Product", "Packing", "Quantity"]]
    rows.extend(
        [
            str(line.number),
            paragraph(line.product_name),
            paragraph(line.packing),
            str(line.quantity),
        ]
        for line in data.lines
    )
    table = Table(rows, colWidths=[15 * mm, 95 * mm, 45 * mm, 25 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9edf2")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story = [*heading, table]
    if data.notes:
        story.extend([Spacer(1, 5 * mm), paragraph("Notes:"), paragraph(data.notes)])

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.drawString(
            15 * mm, 10 * mm, f"Order #{data.number} | {data.status.value}"
        )
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=20 * mm,
        title=f"Purchase order {data.number}",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
