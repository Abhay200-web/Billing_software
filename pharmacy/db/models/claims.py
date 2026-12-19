"""Expiry claims, company returns and damage entries (WP10-B1, WP10-B2)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now
from pharmacy.db.models.masters import Product


class ExpiryClaim(Base):
    __tablename__ = "expiry_claims"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    claim_date: Mapped[dt.date] = mapped_column(index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    company_name: Mapped[str] = mapped_column(String(50))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    lines: Mapped[list[ExpiryClaimLine]] = relationship(
        cascade="all, delete-orphan", order_by="ExpiryClaimLine.line_no"
    )


class ExpiryClaimLine(Base):
    __tablename__ = "expiry_claim_lines"
    __table_args__ = (
        UniqueConstraint("claim_id", "line_no"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(
        ForeignKey("expiry_claims.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(50))
    packing: Mapped[str] = mapped_column(String(15))
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    reason: Mapped[str] = mapped_column(String(50), default="")
    is_adjusted: Mapped[bool] = mapped_column(default=False, server_default="0")

    product: Mapped[Product] = relationship()
    claim: Mapped[ExpiryClaim] = relationship(viewonly=True)


class CompanyReturn(Base):
    """Expiry goods sent back to a company (WP10-B2, FR-CLM-02).

    Value and stock only: no supplier dues and no debit note (HANDOFF B26).
    """

    __tablename__ = "company_returns"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    return_date: Mapped[dt.date] = mapped_column(index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    company_name: Mapped[str] = mapped_column(String(50))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    lines: Mapped[list[CompanyReturnLine]] = relationship(
        cascade="all, delete-orphan", order_by="CompanyReturnLine.line_no"
    )


class CompanyReturnLine(Base):
    __tablename__ = "company_return_lines"
    __table_args__ = (
        UniqueConstraint("return_id", "line_no"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("free_quantity >= 0", name="free_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    return_id: Mapped[int] = mapped_column(
        ForeignKey("company_returns.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int]
    # Optional link to a claim line; the reference stays if the claim is edited.
    claim_line_id: Mapped[int | None] = mapped_column(
        ForeignKey("expiry_claim_lines.id", ondelete="SET NULL"), index=True
    )
    claim_reference: Mapped[str] = mapped_column(String(20), default="")
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(50))
    packing: Mapped[str] = mapped_column(String(15))
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]
    free_quantity: Mapped[int] = mapped_column(default=0, server_default="0")
    # Shown beside the value and not added to it (HANDOFF B26 answer 3).
    cgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    igst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    product: Mapped[Product] = relationship()


class DamageEntry(Base):
    """The shop's own write-off of damaged stock (WP10-B2, FR-RET-06)."""

    __tablename__ = "damage_entries"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    entry_date: Mapped[dt.date] = mapped_column(index=True)
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    lines: Mapped[list[DamageEntryLine]] = relationship(
        cascade="all, delete-orphan", order_by="DamageEntryLine.line_no"
    )


class DamageEntryLine(Base):
    """Quantity and rate for reference only: a damage entry has no money total."""

    __tablename__ = "damage_entry_lines"
    __table_args__ = (
        UniqueConstraint("entry_id", "line_no"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("damage_entries.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(50))
    packing: Mapped[str] = mapped_column(String(15))
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]

    product: Mapped[Product] = relationship()
