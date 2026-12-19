"""The A4 bill, from the print data of the billing service (FR-BIL-17, D21)."""

from html import escape

from PySide6.QtWidgets import QWidget

from pharmacy.common.dates import format_expiry
from pharmacy.services.billing.printing import BillPrintData
from pharmacy.ui.common import printing

_TABLE = "<table width='100%' cellspacing='0' cellpadding='2'>"


def _lines(*texts: str) -> str:
    return "<br>".join(escape(text) for text in texts if text)


def _row(cells, tag: str = "td", right_from: int = 99) -> str:
    out = []
    for index, text in enumerate(cells):
        align = "right" if index >= right_from else "left"
        out.append(f"<{tag} align='{align}'>{escape(str(text))}</{tag}>")
    return f"<tr>{''.join(out)}</tr>"


def _title(data: BillPrintData) -> str:
    if data.not_a_bill:
        return "NOT A BILL (training)"
    title = f"GST INVOICE - {'CASH' if data.is_cash else 'CREDIT'}"
    return f"{title} - CANCELLED" if data.is_cancelled else title


def bill_html(data: BillPrintData) -> str:
    shop, buyer = data.shop, data.buyer
    seller = _lines(
        *shop.address_lines,
        "Phone: " + ", ".join(shop.phones) if shop.phones else "",
        f"GSTIN: {shop.gstin}" if shop.gstin else "",
        f"State code: {shop.state_code}" if shop.state_code else "",
        "DL: " + ", ".join(shop.drug_licences) if shop.drug_licences else "",
    )
    customer = _lines(
        buyer.name,
        *buyer.address_lines,
        buyer.place,
        f"Phone: {buyer.phone}" if buyer.phone else "",
        f"GSTIN: {buyer.gstin}" if buyer.gstin else "",
        "DL: " + ", ".join(buyer.drug_licences) if buyer.drug_licences else "",
    )
    about = _lines(
        f"Bill no: {data.number}" if data.number is not None else "",
        f"Date: {data.bill_date:%d-%m-%Y}",
        f"Salesman: {data.salesman_code}" if data.salesman_code else "",
        f"Bill {data.earlier_bills_today + 1} of the day for this customer"
        if data.earlier_bills_today
        else "",
    )
    heads = (
        "No",
        "Mfr",
        "Product",
        "Pack",
        "HSN",
        "Batch",
        "Exp",
        "Qty",
        "Free",
        "MRP",
        "Rate",
        "GST%",
        "Disc",
        "Amount",
    )
    items = "".join(
        _row(
            (
                line.number,
                line.mfr,
                line.product_name,
                line.packing,
                line.hsn_code,
                line.batch_no,
                format_expiry(line.expiry_date),
                line.quantity,
                line.free_quantity or "",
                line.mrp,
                line.rate,
                line.gst_percent,
                line.discount,
                line.total,
            ),
            right_from=7,
        )
        for line in data.lines
    )
    taxes = "".join(
        _row((row.gst_percent, row.taxable, row.cgst, row.sgst), right_from=0)
        for row in data.tax_rows
    )
    totals = "".join(
        _row(pair, right_from=1)
        for pair in (
            ("Amount", data.amount),
            ("Discount", data.discount),
            ("Taxable", data.taxable),
            ("CGST", data.cgst),
            ("SGST", data.sgst),
            ("Bill discount", data.cash_discount),
            ("Rounding", data.rounding),
        )
    )
    bank = _lines(
        f"Bank: {shop.bank_name}" if shop.bank_name else "",
        f"A/c: {shop.bank_account_number}" if shop.bank_account_number else "",
        f"IFSC: {shop.ifsc}" if shop.ifsc else "",
    )
    return (
        f"<h2>{escape(shop.name)}</h2>"
        f"{_TABLE}<tr><td width='50%'>{seller}</td><td>{about}</td></tr></table>"
        f"<h3>{escape(_title(data))}</h3><p>{customer}</p><hr>"
        f"{_TABLE}<thead>{_row(heads, 'th', 7)}</thead>{items}</table><hr>"
        f"{_TABLE}<tr><td width='60%'>{_TABLE}"
        f"{_row(('GST%', 'Taxable', 'CGST', 'SGST'), 'th', 0)}{taxes}</table></td>"
        f"<td>{_TABLE}{totals}</table></td></tr></table>"
        f"<h3 align='right'>Net Rs {data.net}</h3>"
        f"<p>{escape(data.amount_in_words)}</p><p>{bank}</p>"
        f"<p align='right'>For {escape(shop.name)}</p>"
    )


def preview_bill(parent: QWidget, data: BillPrintData) -> None:
    printing.preview(parent, bill_html(data))
