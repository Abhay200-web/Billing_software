"""Accounts transfer (WP13-B1, FR-ACC-01; legacy FRMACTR).

Turns the shop's bills, receipts and purchases into entries for the accounts
package. Each entry moves an amount from a debit account to a credit account.
The ledger codes come from Settings, never from the code. A document is posted
once: a later transfer skips what an earlier one took.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.accounts import AccountTransfer, LedgerEntry
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer
from pharmacy.db.models.purchase import Purchase
from pharmacy.db.models.receipts import Receipt
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.receipts.receipts import ReceiptMode
from pharmacy.services.security import activity
from pharmacy.services.settings import get_text

SCREEN_ACCOUNTS = "accounts"
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class _Posting:
    date: dt.date
    debit: str
    credit: str
    amount: Decimal
    narration: str
    source: str
    source_id: int
    part: str


class _Codes:
    """The ledger codes in Settings, asked for only when an entry needs one."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def __call__(self, key: str) -> str:
        code = get_text(self._session, key)
        if not code:
            label = key.removeprefix("ledger_").replace("_", " ")
            raise InvalidInput(f"Set the ledger code for {label} in Settings first.")
        return code

    def supplier(self, supplier_code: str) -> str:
        return self("ledger_supplier_prefix") + supplier_code


def _posted(session: Session) -> set[tuple[str, int]]:
    rows = session.execute(select(LedgerEntry.source, LedgerEntry.source_id))
    return {(source, source_id) for source, source_id in rows}


def _credit_bills(
    session: Session, up_to: dt.date, posted: set[tuple[str, int]], codes: _Codes
) -> list[_Posting]:
    bills = session.scalars(
        select(Bill)
        .where(
            Bill.is_cancelled.is_(False),
            Bill.is_cash.is_(False),
            Bill.bill_date <= up_to,
        )
        .order_by(Bill.bill_date, Bill.financial_year, Bill.number)
    )
    postings = []
    for bill in bills:
        if ("bill", bill.id) in posted or bill.net <= 0:
            continue
        customer = session.get(Customer, bill.customer_id)
        if customer is None:
            raise InvalidInput(f"Credit bill {bill.number} has no customer.")
        postings.append(
            _Posting(
                bill.bill_date,
                customer.code,
                codes("ledger_sales"),
                bill.net,
                f"BILL NO - {bill.financial_year}/{bill.number}",
                "bill",
                bill.id,
                "sale",
            )
        )
    return postings


def _cash_days(
    session: Session, up_to: dt.date, posted: set[tuple[str, int]], codes: _Codes
) -> list[_Posting]:
    bills = session.scalars(
        select(Bill).where(
            Bill.is_cancelled.is_(False),
            Bill.is_cash.is_(True),
            Bill.bill_date <= up_to,
        )
    )
    totals: dict[dt.date, Decimal] = {}
    for bill in bills:
        totals[bill.bill_date] = totals.get(bill.bill_date, ZERO) + bill.net
    return [
        _Posting(
            day,
            codes("ledger_cash"),
            codes("ledger_sales"),
            total,
            f"CASH BILL - {day:%d-%m-%Y}",
            "cash_day",
            day.toordinal(),
            "sale",
        )
        for day, total in sorted(totals.items())
        if total > 0 and ("cash_day", day.toordinal()) not in posted
    ]


def _receipts(
    session: Session, up_to: dt.date, posted: set[tuple[str, int]], codes: _Codes
) -> list[_Posting]:
    receipts = session.scalars(
        select(Receipt)
        .where(Receipt.is_cancelled.is_(False), Receipt.receipt_date <= up_to)
        .order_by(Receipt.receipt_date, Receipt.financial_year, Receipt.number)
    )
    postings = []
    for receipt in receipts:
        if ("receipt", receipt.id) in posted or receipt.amount <= 0:
            continue
        is_cash = receipt.mode == ReceiptMode.CASH.value
        narration = f"R/NO - {receipt.financial_year}/{receipt.number}"
        if receipt.cheque_number:
            narration += f" {receipt.mode} {receipt.cheque_number}"
        postings.append(
            _Posting(
                # As the old program: the day the bank paid, if it is known.
                receipt.cleared_date or receipt.receipt_date,
                codes("ledger_cash" if is_cash else "ledger_bank"),
                receipt.customer.code,
                receipt.amount,
                narration,
                "receipt",
                receipt.id,
                "receipt",
            )
        )
    return postings


def _purchase_parts(purchase: Purchase) -> list[tuple[str, str, Decimal]]:
    """(part, tax account setting, amount): what the supplier invoice is made of."""
    taxes = [
        ("cgst", "ledger_cgst_paid", purchase.cgst),
        ("sgst", "ledger_sgst_paid", purchase.sgst),
        ("igst", "ledger_igst_paid", purchase.igst),
    ]
    tax = sum((amount for _, _, amount in taxes), ZERO)
    # Goods are what is left, so the parts always add up to the invoice total.
    goods = purchase.net - tax - purchase.rounding
    return [("goods", "ledger_purchase", goods), *taxes]


def _purchase_postings(purchase: Purchase, codes: _Codes) -> list[_Posting]:
    supplier = codes.supplier(purchase.supplier.code)
    narration = f"INV NO - {purchase.invoice_number}/{purchase.invoice_date:%d-%m-%Y}"

    def post(debit: str, credit: str, amount: Decimal, part: str) -> _Posting:
        return _Posting(
            purchase.entry_date,
            debit,
            credit,
            amount,
            narration,
            "purchase",
            purchase.id,
            part,
        )

    postings = [
        post(codes(setting), supplier, amount, part)
        for part, setting, amount in _purchase_parts(purchase)
        if amount > 0
    ]
    if purchase.rounding > 0:
        postings.append(
            post(codes("ledger_rounding"), supplier, purchase.rounding, "rounding")
        )
    elif purchase.rounding < 0:
        postings.append(
            post(supplier, codes("ledger_rounding"), -purchase.rounding, "rounding")
        )
    return postings


def _purchases(
    session: Session, up_to: dt.date, posted: set[tuple[str, int]], codes: _Codes
) -> list[_Posting]:
    purchases = session.scalars(
        select(Purchase)
        .where(Purchase.is_cancelled.is_(False), Purchase.entry_date <= up_to)
        .order_by(Purchase.entry_date, Purchase.financial_year, Purchase.number)
    )
    return [
        posting
        for purchase in purchases
        if ("purchase", purchase.id) not in posted and purchase.net > 0
        for posting in _purchase_postings(purchase, codes)
    ]


def transfer_accounts(session: Session, user: User, up_to: dt.date) -> AccountTransfer:
    """Post every bill, receipt and purchase up to a date that is not posted yet.

    Cash bills are posted as one total for each day. Cancelled documents are
    left out. A cash day, bill, receipt or purchase changed after it was posted
    is not posted again: the transfer check (WP13-B2) shows such differences.
    """
    with unit_of_work(session):
        codes, posted = _Codes(session), _posted(session)
        postings = [
            posting
            for build in (_credit_bills, _cash_days, _receipts, _purchases)
            for posting in build(session, up_to, posted, codes)
        ]
        if not postings:
            raise InvalidInput("There is nothing new to transfer up to that date.")
        transfer = AccountTransfer(
            up_to_date=up_to,
            user_id=user.id,
            entries=[
                LedgerEntry(
                    entry_date=p.date,
                    debit_code=p.debit,
                    credit_code=p.credit,
                    amount=p.amount,
                    narration=p.narration[:100],
                    source=p.source,
                    source_id=p.source_id,
                    part=p.part,
                )
                for p in postings
            ],
        )
        session.add(transfer)
        activity.log(
            session,
            user,
            SCREEN_ACCOUNTS,
            "Accounts transfer",
            f"up to {up_to}, {len(postings)} entries",
        )
    return transfer


def last_transfer_date(session: Session) -> dt.date | None:
    """The date the newest transfer went up to, for the screen to suggest the next."""
    return session.scalar(
        select(AccountTransfer.up_to_date)
        .order_by(AccountTransfer.up_to_date.desc())
        .limit(1)
    )
