"""Money received from customers (WP09-B1). Legacy tables: RECEIPTENTRYMASTER
and RECEIPTENTRYDETAILS.

A receipt is split over the bills it pays. All money is in rupees (decision
D15).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer


class Receipt(Base):
    __tablename__ = "receipts"
    # Numbers start again each financial year (D19).
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]  # the year in which it starts, on 1 April
    number: Mapped[int]
    receipt_date: Mapped[dt.date] = mapped_column(index=True)
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    salesman_id: Mapped[int | None] = mapped_column(ForeignKey("salesmen.id"))
    paper_number: Mapped[str] = mapped_column(String(10), default="")  # receipt book

    mode: Mapped[str] = mapped_column(String(6))  # ReceiptMode
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Noted only: it does not change what the customer owes.
    bank_charges: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    # For a cheque or DD.
    cheque_number: Mapped[str] = mapped_column(String(20), default="")
    cheque_date: Mapped[dt.date | None]
    bank_name: Mapped[str] = mapped_column(String(50), default="")
    # The day the bank paid it (FR-RCP-05). Empty: not cleared yet.
    cleared_date: Mapped[dt.date | None]

    # A cancelled receipt is kept, and its number is never used again.
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")

    customer: Mapped[Customer] = relationship()
    bills: Mapped[list[ReceiptBill]] = relationship(
        cascade="all, delete-orphan", order_by="ReceiptBill.id"
    )


class ReceiptBill(Base):
    """How much of one receipt paid one bill."""

    __tablename__ = "receipt_bills"
    __table_args__ = (UniqueConstraint("receipt_id", "bill_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(
        ForeignKey("receipts.id", ondelete="CASCADE"), index=True
    )
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    bill: Mapped[Bill] = relationship()


class CustomerRelease(Base):
    """One permission to bill a customer who has old unpaid bills (FR-REC-04,
    legacy RELEASE). Rows are kept after the permission is used."""

    __tablename__ = "customer_releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    released_on: Mapped[dt.date] = mapped_column(index=True)
    released_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    customer: Mapped[Customer] = relationship()
