"""Entries posted for the accounts package (WP13-B1, FR-ACC-01).

Each entry moves one amount from a debit account to a credit account, so the
debits and credits of any period are equal. Money is in rupees (decision D15).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now


class AccountTransfer(Base):
    """One run of the accounts transfer. Its entries are kept for ever."""

    __tablename__ = "account_transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    up_to_date: Mapped[dt.date]
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    entries: Mapped[list[LedgerEntry]] = relationship(
        cascade="all, delete-orphan", order_by="LedgerEntry.id"
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    # A document part is posted once: a second transfer skips it.
    __table_args__ = (UniqueConstraint("source", "source_id", "part"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    transfer_id: Mapped[int] = mapped_column(
        ForeignKey("account_transfers.id", ondelete="CASCADE"), index=True
    )
    entry_date: Mapped[dt.date] = mapped_column(index=True)
    debit_code: Mapped[str] = mapped_column(String(15))
    credit_code: Mapped[str] = mapped_column(String(15))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    narration: Mapped[str] = mapped_column(String(100))
    # What it came from: "bill", "cash_day" (source_id is the date's ordinal),
    # "receipt" or "purchase".
    source: Mapped[str] = mapped_column(String(10))
    source_id: Mapped[int]
    part: Mapped[str] = mapped_column(String(10))
