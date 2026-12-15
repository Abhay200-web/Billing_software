"""Everything a printed sales bill shows (WP07-B5, FR-BIL-17).

Only the data: the page is drawn by the billing screen (WP07-F1). The fields are
those of the legacy printouts (Billing.bas PRINTLAZERBILL and GSTBILLFORM), and
the GST invoice, the simple bill and their copies all use them.

Amounts and names kept on the bill are read from it. The product's name, packing
and MFR, and the customer's place and drug licences, are read as they are today.

The amount in words is `rupees_in_words` of the net amount (WP16-B2). Its text ends with
"Only". Not here yet: credit and debit notes (WP08).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pharmacy.common.rupees import rupees_in_words
from pharmacy.db.models.billing import Bill, BillLine
from pharmacy.db.models.masters import Customer, Product, Salesman
from pharmacy.services import settings
from pharmacy.services.masters._common import get_or_not_found

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class ShopDetails:
    name: str
    address_lines: tuple[str, ...]
    phones: tuple[str, ...]
    gstin: str
    state_code: str
    drug_licences: tuple[str, ...]
    bank_name: str
    bank_account_number: str
    ifsc: str
    logo_path: Path | None


@dataclass(frozen=True)
class Buyer:
    name: str
    address_lines: tuple[str, ...]
    place: str
    phone: str
    gstin: str
    drug_licences: tuple[str, ...]


@dataclass(frozen=True)
class PrintLine:
    number: int
    mfr: str
    product_name: str
    packing: str
    hsn_code: str
    batch_no: str
    expiry_date: date | None
    quantity: int
    free_quantity: int
    mrp: Decimal
    rate: Decimal
    gst_percent: Decimal
    amount: Decimal  # quantity x rate, before discounts
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    total: Decimal


@dataclass(frozen=True)
class TaxRow:
    """One row of the GST summary under the lines."""

    gst_percent: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal

    @property
    def tax(self) -> Decimal:
        return self.cgst + self.sgst


@dataclass(frozen=True)
class BillPrintData:
    shop: ShopDetails
    buyer: Buyer
    number: int | None  # None on a dummy bill
    bill_date: date
    is_cash: bool
    is_cancelled: bool
    not_a_bill: bool  # print NOT A BILL
    salesman_code: str
    earlier_bills_today: int  # the legacy copy prints "2nd bill" and so on
    lines: tuple[PrintLine, ...]
    tax_rows: tuple[TaxRow, ...]
    amount: Decimal  # before discounts and tax
    discount: Decimal  # the line discounts
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    cash_discount: Decimal  # taken off the whole bill
    rounding: Decimal  # can be less than 0
    net: Decimal
    amount_in_words: str  # of the net amount; already ends with "Only"


def bill_print_data(session: Session, bill_id: int) -> BillPrintData:
    """The print data of a saved bill. A cancelled bill is marked, not refused."""
    bill = get_or_not_found(session, Bill, bill_id, "bill")
    return _print_data(session, bill, not_a_bill=False)


def dummy_print_data(session: Session, bill: Bill) -> BillPrintData:
    """The print data of a training bill from dummy_bill(). It has no number."""
    return _print_data(session, bill, not_a_bill=True)


def _print_data(session: Session, bill: Bill, *, not_a_bill: bool) -> BillPrintData:
    customer = (
        None if bill.customer_id is None else session.get(Customer, bill.customer_id)
    )
    salesman = (
        None if bill.salesman_id is None else session.get(Salesman, bill.salesman_id)
    )
    lines = tuple(
        _line(session, number, line) for number, line in enumerate(bill.lines, 1)
    )
    return BillPrintData(
        shop=_shop(session),
        buyer=_buyer(bill, customer),
        number=None if not_a_bill else bill.number,
        bill_date=bill.bill_date,
        is_cash=bill.is_cash,
        is_cancelled=bool(bill.is_cancelled),
        not_a_bill=not_a_bill,
        salesman_code="" if salesman is None else salesman.code,
        earlier_bills_today=0 if not_a_bill else _earlier_bills(session, bill),
        lines=lines,
        tax_rows=_tax_rows(lines),
        amount=sum((line.amount for line in lines), _ZERO),
        discount=sum((line.discount for line in lines), _ZERO),
        taxable=bill.taxable,
        cgst=bill.cgst,
        sgst=bill.sgst,
        cash_discount=bill.bill_discount,
        rounding=bill.rounding,
        net=bill.net,
        amount_in_words=rupees_in_words(bill.net),
    )


def _shop(session: Session) -> ShopDetails:
    def text(*keys: str) -> tuple[str, ...]:
        """The filled ones only."""
        values = (settings.get_text(session, key) for key in keys)
        return tuple(value for value in values if value)

    return ShopDetails(
        name=settings.get_text(session, "shop_name"),
        address_lines=text("address_line_1", "address_line_2", "address_line_3"),
        phones=text("phone_1", "phone_2"),
        gstin=settings.get_text(session, "gstin"),
        state_code=settings.get_text(session, "state_code"),
        drug_licences=text("drug_licence_1", "drug_licence_2"),
        bank_name=settings.get_text(session, "bank_name"),
        bank_account_number=settings.get_text(session, "bank_account_number"),
        ifsc=settings.get_text(session, "ifsc"),
        logo_path=settings.get_path(session, "logo_path"),
    )


def _buyer(bill: Bill, customer: Customer | None) -> Buyer:
    address = (bill.address_line_1, bill.address_line_2, bill.address_line_3)
    licences = (
        () if customer is None else (customer.drug_licence_1, customer.drug_licence_2)
    )
    return Buyer(
        name=bill.customer_name,
        address_lines=tuple(line for line in address if line),
        place="" if customer is None else customer.place,
        phone=bill.phone,
        gstin=bill.gstin,
        drug_licences=tuple(licence for licence in licences if licence),
    )


def _line(session: Session, number: int, line: BillLine) -> PrintLine:
    product = get_or_not_found(session, Product, line.product_id, "product")
    discount = line.item_discount + line.discount
    return PrintLine(
        number=number,
        mfr=product.mfr,
        product_name=product.name,
        packing=product.packing,
        hsn_code=line.hsn_code,
        batch_no=line.batch_no,
        expiry_date=line.expiry_date,
        quantity=line.quantity,
        free_quantity=line.free_quantity,
        mrp=line.mrp,
        rate=line.rate,
        gst_percent=line.cgst_percent + line.sgst_percent,
        amount=line.taxable + discount,
        discount=discount,
        taxable=line.taxable,
        cgst=line.cgst,
        sgst=line.sgst,
        total=line.taxable + line.cgst + line.sgst,
    )


def _tax_rows(lines: tuple[PrintLine, ...]) -> tuple[TaxRow, ...]:
    rows = []
    for percent in sorted({line.gst_percent for line in lines}):
        same = [line for line in lines if line.gst_percent == percent]
        rows.append(
            TaxRow(
                gst_percent=percent,
                taxable=sum((line.taxable for line in same), _ZERO),
                cgst=sum((line.cgst for line in same), _ZERO),
                sgst=sum((line.sgst for line in same), _ZERO),
            )
        )
    return tuple(rows)


def _earlier_bills(session: Session, bill: Bill) -> int:
    """This customer's bills of the same day with a smaller number, cancelled
    ones included, as the legacy program counted them."""
    if bill.customer_id is None:
        return 0
    return session.scalar(
        select(func.count())
        .select_from(Bill)
        .where(
            Bill.customer_id == bill.customer_id,
            Bill.bill_date == bill.bill_date,
            Bill.number < bill.number,
        )
    )
