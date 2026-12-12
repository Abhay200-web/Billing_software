"""Stock: batches, stock history and product transfers (WP5, FR-STK-01).

Legacy tables: BATCHDETAILS and PRODUCTTRANSFERLOG.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now
from pharmacy.db.models.masters import Product


class Batch(Base):
    """One lot of a product, with its own expiry, prices and stock.

    Every purchase line makes its own batch, even when the batch number is
    the same. Merging them, as the legacy program tried to, would overwrite
    the old prices and the entry date that decides which stock is oldest.
    """

    __tablename__ = "batches"
    __table_args__ = (CheckConstraint("stock >= 0", name="stock_not_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_no: Mapped[str] = mapped_column(String(15))
    # The last day of the expiry month. Empty only for a no-expiry product.
    expiry_date: Mapped[dt.date | None]
    # In rupees (decision D15).
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    purchase_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    sales_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    ptr: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Changed only by stock posting (WP05-B3).
    stock: Mapped[int] = mapped_column(default=0)
    is_locked: Mapped[bool] = mapped_column(default=False)
    lock_reason: Mapped[str] = mapped_column(String(20), default="")
    entry_date: Mapped[dt.date]

    product: Mapped[Product] = relationship()


class StockMovement(Base):
    """One change to a batch's stock. Rows are never edited or deleted.

    A cancelled document adds the opposite rows, so the history stays complete.
    """

    __tablename__ = "stock_movements"
    __table_args__ = (CheckConstraint("change <> 0", name="change_not_zero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    change: Mapped[int]  # more than 0 adds stock, less than 0 takes it away
    reason: Mapped[str] = mapped_column(String(20))
    reference: Mapped[str] = mapped_column(String(20))  # the document number
    moved_on: Mapped[dt.date] = mapped_column(index=True)

    batch: Mapped[Batch] = relationship()


class ProductTransfer(Base):
    """A product moved to another company under a new code (FR-STK-04).

    The product keeps its id, so its batches, stock history and old
    documents follow it, as in the legacy program.
    """

    __tablename__ = "product_transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    old_code: Mapped[str] = mapped_column(String(7))
    new_code: Mapped[str] = mapped_column(String(7))
    transferred_at: Mapped[dt.datetime] = mapped_column(
        LocalDateTime, default=local_now
    )

    product: Mapped[Product] = relationship()
