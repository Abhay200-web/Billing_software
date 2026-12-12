"""Sales bills (WP07-B2, B3). Legacy tables: BILLMASTER and BILLDETAILS.

A saved bill keeps its own copy of what was printed, so later changes to a
customer, a batch or a tax rate do not change old bills. A line does not copy
the product code or company: they follow a product transfer (AGENTS.md 8).
Before a bill is edited, its rows are copied to the audit tables (BR-08,
legacy EDITBILLMASTER and EDITBILLDETAILS). The column mixins keep the copies
in step with the bill. All money is in rupees (decision D15).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now


def _money() -> Mapped[Decimal]:
    return mapped_column(Numeric(12, 2), default=Decimal(0))


def _percent() -> Mapped[Decimal]:
    return mapped_column(Numeric(5, 2), default=Decimal(0))


class _BillColumns:
    """What a bill says. The edit audit keeps the same columns."""

    financial_year: Mapped[int]  # the year in which it starts, on 1 April
    number: Mapped[int]
    bill_date: Mapped[dt.date] = mapped_column(index=True)
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    is_cash: Mapped[bool]

    # Empty for a cash sale to someone who is not in the customer list.
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id"), index=True
    )
    customer_name: Mapped[str] = mapped_column(String(50))
    address_line_1: Mapped[str] = mapped_column(String(50), default="")
    address_line_2: Mapped[str] = mapped_column(String(50), default="")
    address_line_3: Mapped[str] = mapped_column(String(50), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    gstin: Mapped[str] = mapped_column(Text, default="")
    salesman_id: Mapped[int | None] = mapped_column(ForeignKey("salesmen.id"))
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"))
    supplied_by: Mapped[str] = mapped_column(String(50), default="")
    delivery_date: Mapped[dt.date | None]

    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()
    bill_discount: Mapped[Decimal] = _money()
    rounding: Mapped[Decimal] = _money()  # can be less than 0
    net: Mapped[Decimal] = _money()

    amount_received: Mapped[Decimal] = _money()
    is_settled: Mapped[bool] = mapped_column(default=False)
    kfc_flag: Mapped[bool] = mapped_column(default=False)


class Bill(_BillColumns, Base):
    __tablename__ = "bills"
    # Cash and credit share one number series per financial year (D19).
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # A cancelled bill is kept, and its number is never used again (FR-BIL-14).
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")

    lines: Mapped[list[BillLine]] = relationship(
        cascade="all, delete-orphan", order_by="BillLine.line_no"
    )


class _LineColumns:
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)

    # Copies taken when the bill is saved. Show and print these.
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    mrp: Mapped[Decimal] = _money()
    rate: Mapped[Decimal] = _money()
    hsn_code: Mapped[str] = mapped_column(String(8))

    quantity: Mapped[int]
    free_quantity: Mapped[int] = mapped_column(default=0)
    item_discount_percent: Mapped[Decimal] = _percent()
    discount_percent: Mapped[Decimal] = _percent()
    cgst_percent: Mapped[Decimal] = _percent()
    sgst_percent: Mapped[Decimal] = _percent()
    item_discount: Mapped[Decimal] = _money()
    discount: Mapped[Decimal] = _money()
    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()


class BillLine(_LineColumns, Base):
    """What was sold from one batch."""

    __tablename__ = "bill_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(
        ForeignKey("bills.id", ondelete="CASCADE"), index=True
    )


class BillEditAudit(_BillColumns, Base):
    """A bill as it was before one edit."""

    __tablename__ = "bill_edit_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"), index=True)
    changed_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    lines: Mapped[list[BillEditAuditLine]] = relationship(
        cascade="all, delete-orphan", order_by="BillEditAuditLine.line_no"
    )


class BillEditAuditLine(_LineColumns, Base):
    __tablename__ = "bill_edit_audit_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    audit_id: Mapped[int] = mapped_column(
        ForeignKey("bill_edit_audit.id", ondelete="CASCADE"), index=True
    )
