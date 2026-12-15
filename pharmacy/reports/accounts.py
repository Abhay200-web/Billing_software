"""The accounts transfer as a file for the accounts package (WP13-B1, Q17)."""

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import NotFound
from pharmacy.db.models.accounts import AccountTransfer, LedgerEntry
from pharmacy.db.models.billing import Bill
from pharmacy.reports.export import Table, write_table

HEADERS = ("Date", "Account code", "Debit", "Credit", "Narration")
ZERO = Decimal("0.00")


def transfer_table(session: Session, transfer_id: int) -> Table:
    """Two rows for each entry: the debit account, then the credit account."""
    if session.get(AccountTransfer, transfer_id) is None:
        raise NotFound("The transfer was not found.")
    entries = session.scalars(
        select(LedgerEntry)
        .where(LedgerEntry.transfer_id == transfer_id)
        .order_by(LedgerEntry.id)
    )
    rows = []
    for entry in entries:
        rows.append(
            (entry.entry_date, entry.debit_code, entry.amount, ZERO, entry.narration)
        )
        rows.append(
            (entry.entry_date, entry.credit_code, ZERO, entry.amount, entry.narration)
        )
    return Table(HEADERS, rows)


def write_transfer(session: Session, transfer_id: int, path: Path) -> Path:
    """Write `.csv` (the default for the accounts package) or `.xlsx`."""
    return write_table(path, transfer_table(session, transfer_id))


@dataclass(frozen=True)
class DayCheck:
    """One day: what the bills say and what was posted, for cash and credit."""

    day: dt.date
    bill_cash: Decimal
    bill_credit: Decimal
    posted_cash: Decimal
    posted_credit: Decimal

    @property
    def differs(self) -> bool:
        return (self.bill_cash, self.bill_credit) != (
            self.posted_cash,
            self.posted_credit,
        )


def transfer_check(
    session: Session, date_from: dt.date, date_to: dt.date
) -> list[DayCheck]:
    """Compare each day's bills with the entries posted (FR-ACC-02; FrmTransferCheck).

    A day with nothing on either side is left out. A day not transferred yet
    shows as a difference.
    """
    bills: dict[tuple[dt.date, bool], Decimal] = defaultdict(Decimal)
    for bill in session.scalars(
        select(Bill).where(
            Bill.is_cancelled.is_(False),
            Bill.bill_date.between(date_from, date_to),
        )
    ):
        bills[bill.bill_date, bill.is_cash] += bill.net
    posted: dict[tuple[dt.date, bool], Decimal] = defaultdict(Decimal)
    for entry in session.scalars(
        select(LedgerEntry).where(
            LedgerEntry.source.in_(("bill", "cash_day")),
            LedgerEntry.entry_date.between(date_from, date_to),
        )
    ):
        posted[entry.entry_date, entry.source == "cash_day"] += entry.amount
    days = sorted({day for day, _ in (*bills, *posted)})
    return [
        DayCheck(
            day,
            bills[day, True],
            bills[day, False],
            posted[day, True],
            posted[day, False],
        )
        for day in days
    ]


def transfer_check_table(checks: list[DayCheck]) -> Table:
    rows = [
        (
            check.day,
            check.posted_cash,
            check.posted_credit,
            check.bill_cash,
            check.bill_credit,
            "DIFFERENT" if check.differs else "",
        )
        for check in checks
    ]
    headers = (
        "Date",
        "Accounts cash",
        "Accounts credit",
        "Bills cash",
        "Bills credit",
        "Check",
    )
    return Table(headers, rows)
