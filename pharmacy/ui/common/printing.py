"""Print a list on A4, with a preview first (FR-MST printed lists, decision D9)."""

from collections.abc import Sequence
from html import escape

from PySide6.QtCore import QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QFont,
    QPagedPaintDevice,
    QPageSize,
    QPainter,
    QTextDocument,
)
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import QWidget

Group = tuple[str, Sequence[Sequence[str]]]  # (heading or "", rows of cell texts)


def list_html(
    shop_name: str, title: str, headers: Sequence[str], groups: Sequence[Group]
) -> str:
    """The list as a table. The column headings repeat on every page."""
    heads = "".join(f"<th align='left'>{escape(text)}</th>" for text in headers)
    body = []
    for heading, rows in groups:
        if heading:
            body.append(
                f"<tr><td colspan='{len(headers)}'><b>{escape(heading)}</b></td></tr>"
            )
        for row in rows:
            cells = "".join(f"<td>{escape(text)}</td>" for text in row)
            body.append(f"<tr>{cells}</tr>")
    return (
        f"<h2>{escape(shop_name)}</h2><h3>{escape(title)}</h3>"
        "<table width='100%' cellspacing='0' cellpadding='3'>"
        f"<thead><tr>{heads}</tr></thead>{''.join(body)}</table>"
    )


def paint_document(html: str, printer: QPagedPaintDevice) -> int:
    """Draw the pages with "Page x of y" below each. Return the page count.

    Takes a printer or a PDF writer.
    """
    document = QTextDocument()
    document.documentLayout().setPaintDevice(printer)
    document.setDefaultFont(QFont("Segoe UI", 9))
    # Paper is white: without this, Windows dark mode prints white text.
    document.setDefaultStyleSheet("h2, h3, p, th, td, b { color: black; }")
    document.setHtml(html)
    area = printer.pageLayout().paintRectPixels(printer.resolution())
    footer = printer.resolution() // 3  # a third of an inch
    height = area.height() - footer
    document.setPageSize(QSizeF(area.width(), height))
    pages = document.pageCount()
    painter = QPainter(printer)
    painter.setFont(QFont("Segoe UI", 8))
    try:
        for page in range(pages):
            if page:
                printer.newPage()
            painter.save()
            painter.translate(0, -page * height)
            document.drawContents(
                painter, QRectF(0, page * height, area.width(), height)
            )
            painter.restore()
            painter.drawText(
                QRectF(0, height, area.width(), footer),
                Qt.AlignmentFlag.AlignCenter,
                f"Page {page + 1} of {pages}",
            )
    finally:
        painter.end()
    return pages


def a4_printer() -> QPrinter:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    return printer


def preview(parent: QWidget, html: str) -> None:
    """Show the pages; the user prints from the preview window."""
    printer = a4_printer()  # must outlive the dialog, which does not keep it
    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle("Print preview")
    dialog.resize(900, 700)
    dialog.paintRequested.connect(lambda device: paint_document(html, device))
    dialog.exec()
