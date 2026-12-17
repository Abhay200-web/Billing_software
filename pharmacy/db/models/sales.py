"""Saved sales returns and historical line snapshots (WP08-B1)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch


class SalesReturn(Base):
    __tablename__ = "sales_returns"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    return_date: Mapped[dt.date] = mapped_column(index=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"), index=True)
    bill_number: Mapped[int]
    bill_financial_year: Mapped[int]
    bill_date: Mapped[dt.date]
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id"), index=True
    )
    customer_name: Mapped[str] = mapped_column(String(50))
    is_cash: Mapped[bool]
    full_bill: Mapped[bool]
    product_value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cgst: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sgst: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    net: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    lines: Mapped[list[SalesReturnLine]] = relationship(
        cascade="all, delete-orphan", order_by="SalesReturnLine.line_no"
    )


class SalesReturnLine(Base):
    __tablename__ = "sales_return_lines"
    __table_args__ = (
        UniqueConstraint("return_id", "line_no"),
        UniqueConstraint(
            "return_id", "bill_line_id", name="uq_sales_return_lines_source"
        ),
        CheckConstraint(
            "quantity >= 0 AND free_quantity >= 0 AND quantity + free_quantity > 0",
            name="positive_quantity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    return_id: Mapped[int] = mapped_column(
        ForeignKey("sales_returns.id", ondelete="CASCADE"), index=True
    )
    # As for purchase returns, cancelled history survives replacement of source lines.
    bill_line_id: Mapped[int | None] = mapped_column(
        ForeignKey("bill_lines.id", ondelete="SET NULL"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    hsn_code: Mapped[str] = mapped_column(String(8))
    cgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    quantity: Mapped[int]
    free_quantity: Mapped[int]
    product_value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cgst: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sgst: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    product: Mapped[Product] = relationship()
    batch: Mapped[Batch] = relationship()
