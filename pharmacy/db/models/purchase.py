"""Purchase entry (WP06-B1). Historical prices and tax rates belong to each line."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    extract,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now
from pharmacy.db.models.masters import Account, Company, Product, Supplier
from pharmacy.db.models.stock import Batch


def _money() -> Mapped[Decimal]:
    return mapped_column(Numeric(12, 2), default=Decimal("0.00"))


class Purchase(Base):
    __tablename__ = "purchase_headers"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    entry_date: Mapped[dt.date] = mapped_column(index=True)
    invoice_number: Mapped[str] = mapped_column(String(15))
    invoice_date: Mapped[dt.date]
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(50))
    supplier_gstin: Mapped[str] = mapped_column(Text)
    tax_mode: Mapped[str] = mapped_column(String(10))
    gross: Mapped[Decimal] = _money()
    discount: Mapped[Decimal] = _money()
    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()
    igst: Mapped[Decimal] = _money()
    other_charges: Mapped[Decimal] = _money()
    calculated_total: Mapped[Decimal] = _money()
    supplier_invoice_total: Mapped[Decimal] = _money()
    rounding: Mapped[Decimal] = _money()
    net: Mapped[Decimal] = _money()
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    supplier: Mapped[Supplier] = relationship()
    lines: Mapped[list[PurchaseLine]] = relationship(
        cascade="all, delete-orphan", order_by="PurchaseLine.line_no"
    )


class PurchaseLine(Base):
    __tablename__ = "purchase_lines"
    __table_args__ = (UniqueConstraint("purchase_id", "line_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_headers.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    quantity: Mapped[int]
    free_quantity: Mapped[int]
    mrp: Mapped[Decimal] = _money()
    purchase_rate: Mapped[Decimal] = _money()
    sales_rate: Mapped[Decimal] = _money()
    ptr: Mapped[Decimal] = _money()
    mrp_changed: Mapped[bool]
    purchase_rate_changed: Mapped[bool]
    sales_rate_changed: Mapped[bool]
    ptr_changed: Mapped[bool]
    discount_kind: Mapped[str] = mapped_column(String(10))
    discount_value: Mapped[Decimal] = _money()
    tax_code: Mapped[str] = mapped_column(String(5))
    cgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    igst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    gross: Mapped[Decimal] = _money()
    discount: Mapped[Decimal] = _money()
    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()
    igst: Mapped[Decimal] = _money()
    total: Mapped[Decimal] = _money()

    product: Mapped[Product] = relationship()
    batch: Mapped[Batch] = relationship()


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("financial_year", "number"),
        CheckConstraint("status IN ('OPEN', 'CANCELLED')", name="valid_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    order_date: Mapped[dt.date] = mapped_column(index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    company_name: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="OPEN")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    company: Mapped[Company] = relationship()
    lines: Mapped[list[PurchaseOrderLine]] = relationship(
        cascade="all, delete-orphan", order_by="PurchaseOrderLine.line_no"
    )


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        UniqueConstraint("order_id", "line_no"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    product_name: Mapped[str] = mapped_column(Text)
    packing: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int]

    product: Mapped[Product] = relationship()


class PurchaseReturn(Base):
    __tablename__ = "purchase_returns"
    __table_args__ = (UniqueConstraint("financial_year", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    return_date: Mapped[dt.date] = mapped_column(index=True)
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_headers.id"), index=True
    )
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(50))
    supplier_gstin: Mapped[str] = mapped_column(Text)
    invoice_number: Mapped[str] = mapped_column(String(15))
    invoice_date: Mapped[dt.date]
    tax_mode: Mapped[str] = mapped_column(String(10))
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    gross: Mapped[Decimal] = _money()
    discount: Mapped[Decimal] = _money()
    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()
    igst: Mapped[Decimal] = _money()
    net: Mapped[Decimal] = _money()
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    lines: Mapped[list[PurchaseReturnLine]] = relationship(
        cascade="all, delete-orphan", order_by="PurchaseReturnLine.line_no"
    )


class PurchaseReturnLine(Base):
    __tablename__ = "purchase_return_lines"
    __table_args__ = (
        UniqueConstraint("return_id", "line_no"),
        UniqueConstraint(
            "return_id", "purchase_line_id", name="uq_purchase_return_lines_source"
        ),
        CheckConstraint(
            "quantity >= 0 AND free_quantity >= 0 AND quantity + free_quantity > 0",
            name="positive_quantity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    return_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_returns.id", ondelete="CASCADE"), index=True
    )
    # Cancelled returns survive subsequent replacement of the purchase's lines.
    purchase_line_id: Mapped[int | None] = mapped_column(
        ForeignKey("purchase_lines.id", ondelete="SET NULL"), index=True
    )
    line_no: Mapped[int]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"), index=True)
    batch_no: Mapped[str] = mapped_column(String(15))
    expiry_date: Mapped[dt.date | None]
    quantity: Mapped[int]
    free_quantity: Mapped[int]
    mrp: Mapped[Decimal] = _money()
    purchase_rate: Mapped[Decimal] = _money()
    sales_rate: Mapped[Decimal] = _money()
    ptr: Mapped[Decimal] = _money()
    tax_code: Mapped[str] = mapped_column(String(5))
    cgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sgst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    igst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    gross: Mapped[Decimal] = _money()
    discount: Mapped[Decimal] = _money()
    taxable: Mapped[Decimal] = _money()
    cgst: Mapped[Decimal] = _money()
    sgst: Mapped[Decimal] = _money()
    igst: Mapped[Decimal] = _money()
    total: Mapped[Decimal] = _money()

    product: Mapped[Product] = relationship()
    batch: Mapped[Batch] = relationship()


class SupplierDebitNote(Base):
    __tablename__ = "supplier_debit_notes"
    __table_args__ = (
        UniqueConstraint("financial_year", "number"),
        CheckConstraint(
            "full_amount >= 0 AND discount >= 0 AND discount <= full_amount",
            name="valid_amounts",
        ),
        CheckConstraint("final_amount >= 0", name="nonnegative_final_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    note_date: Mapped[dt.date] = mapped_column(index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(50), default="")
    full_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    final_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    supplier: Mapped[Supplier] = relationship()
    lines: Mapped[list[SupplierDebitNoteLine]] = relationship(
        cascade="all, delete-orphan", order_by="SupplierDebitNoteLine.id"
    )


class SupplierDebitNoteLine(Base):
    __tablename__ = "supplier_debit_note_lines"
    __table_args__ = (
        UniqueConstraint("note_id", "purchase_id"),
        CheckConstraint("amount > 0", name="positive_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(
        ForeignKey("supplier_debit_notes.id", ondelete="CASCADE"), index=True
    )
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_headers.id"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    purchase: Mapped[Purchase] = relationship()


class SupplierPayment(Base):
    __tablename__ = "supplier_payments"
    __table_args__ = (
        UniqueConstraint("financial_year", "number"),
        CheckConstraint("amount > 0", name="positive_amount"),
        CheckConstraint("mode IN ('cash', 'cheque', 'dd')", name="valid_mode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year: Mapped[int]
    number: Mapped[int]
    payment_date: Mapped[dt.date] = mapped_column(index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(50))
    mode: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cheque_number: Mapped[str] = mapped_column(String(20), default="")
    cheque_date: Mapped[dt.date | None]
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    bank_name: Mapped[str] = mapped_column(String(50), default="")
    is_cancelled: Mapped[bool] = mapped_column(default=False, server_default="0")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    supplier: Mapped[Supplier] = relationship()
    account: Mapped[Account | None] = relationship()
    lines: Mapped[list[SupplierPaymentLine]] = relationship(
        cascade="all, delete-orphan", order_by="SupplierPaymentLine.id"
    )


class SupplierPaymentLine(Base):
    __tablename__ = "supplier_payment_lines"
    __table_args__ = (
        UniqueConstraint("payment_id", "purchase_id"),
        CheckConstraint("amount > 0", name="positive_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("supplier_payments.id", ondelete="CASCADE"), index=True
    )
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_headers.id"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    purchase: Mapped[Purchase] = relationship()


# Calendar invoice year, not the entry's financial year. Cancelled copies may repeat.
Index(
    "uq_purchase_active_supplier_invoice",
    Purchase.supplier_id,
    Purchase.invoice_number,
    extract("year", Purchase.invoice_date),
    unique=True,
    sqlite_where=Purchase.is_cancelled.is_(False),
    postgresql_where=Purchase.is_cancelled.is_(False),
)
