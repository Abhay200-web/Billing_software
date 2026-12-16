"""Expiry claims and saved batch/price snapshots (WP10-B1, FR-CLM-01)."""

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
