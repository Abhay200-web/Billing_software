"""The accounts transfer as a file for the accounts package (WP13-B1, Q17)."""

from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import NotFound
from pharmacy.db.models.accounts import AccountTransfer, LedgerEntry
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
