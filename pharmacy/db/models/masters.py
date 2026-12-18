"""Master data: the lists that products, stock and bills pick from (WP3, WP4).

Codes are the numbers the shop types and prints. Other tables refer to a
record by its id, never by its code.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    column,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base


class Company(Base):
    """A manufacturer or principal (FR-MST-02, legacy COMPANYMASTER)."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    # "001" to "999". Product codes start with it, so it never changes.
    code: Mapped[str] = mapped_column(String(3), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    short_name: Mapped[str] = mapped_column(String(7))  # printed on bills
    place: Mapped[str] = mapped_column(String(50), default="")
    address: Mapped[str] = mapped_column(String(150), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")
    account_code: Mapped[str] = mapped_column(String(8), default="")
    group_code: Mapped[str] = mapped_column(String(2), default="")
    ftp_folder: Mapped[str] = mapped_column(String(15), default="")

    divisions: Mapped[list[Division]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Division.number",
    )


class Division(Base):
    """A section within one company (FR-MST-03, legacy DIVISIONMASTER)."""

    __tablename__ = "divisions"
    __table_args__ = (UniqueConstraint("company_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE")
    )
    number: Mapped[int]  # 1 to 39 within the company
    name: Mapped[str] = mapped_column(String(40))
    ftp_folder: Mapped[str] = mapped_column(String(15), default="")

    company: Mapped[Company] = relationship(back_populates="divisions")


class Category(Base):
    """A type of product (FR-MST-04, legacy CATEGORYMASTER)."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)
    name: Mapped[str] = mapped_column(String(40))


class Content(Base):
    """A generic or salt name (FR-MST-05, legacy CONTENTMASTER)."""

    __tablename__ = "contents"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)
    name: Mapped[str] = mapped_column(String(40))


class Store(Base):
    """A store or godown (FR-MST-07)."""

    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)
    name: Mapped[str] = mapped_column(String(40))


class Tax(Base):
    """A GST rate that products pick (FR-MST-06, legacy TAXMASTER).

    Rates are percentages: 2.50 means 2.5%. CGST and SGST apply inside the
    state, IGST outside it.
    """

    __tablename__ = "taxes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)
    name: Mapped[str] = mapped_column(String(40))
    cgst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sgst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    igst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class Route(Base):
    __tablename__ = "routes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))


class Salesman(Base):
    __tablename__ = "salesmen"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    area: Mapped[str] = mapped_column(String(50), default="", server_default="")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))


class Supplier(Base):
    """Who the shop buys from (FR-MST-09, legacy SUPPLIERMASTER)."""

    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    address_line_1: Mapped[str] = mapped_column(String(50), default="")
    address_line_2: Mapped[str] = mapped_column(String(50), default="")
    address_line_3: Mapped[str] = mapped_column(String(50), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    # Retain incorrect lengths so the shop can correct them after a warning.
    gstin: Mapped[str] = mapped_column(Text, default="")


class Account(Base):
    """A bank or ledger account, one list for both (FR-MST-14, 15, ACCMASTER)."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)


class Customer(Base):
    """Customer identity (FR-MST-08); balances belong to document services."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    address_line_1: Mapped[str] = mapped_column(String(50), default="")
    address_line_2: Mapped[str] = mapped_column(String(50), default="")
    address_line_3: Mapped[str] = mapped_column(String(50), default="")
    place: Mapped[str] = mapped_column(String(50), default="")
    area: Mapped[str] = mapped_column(String(50), default="")
    pincode: Mapped[str] = mapped_column(String(15), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    email: Mapped[str] = mapped_column(String(35), default="")
    # Retain incorrect lengths so the shop can correct them after a warning.
    gstin: Mapped[str] = mapped_column(Text, default="")
    drug_licence_1: Mapped[str] = mapped_column(String(25), default="")
    drug_licence_2: Mapped[str] = mapped_column(String(25), default="")
    cst_number: Mapped[str] = mapped_column(String(25), default="")
    kgst_number: Mapped[str] = mapped_column(String(25), default="")
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    # Lets one bill through despite old unpaid bills. Set only by release.py.
    released: Mapped[bool] = mapped_column(default=False)
    # How long a credit bill may stay unpaid before billing warns. 0: no limit.
    credit_days: Mapped[int] = mapped_column(default=0, server_default="0")
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"))
    salesman_id: Mapped[int | None] = mapped_column(ForeignKey("salesmen.id"))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id"))

    route: Mapped[Route | None] = relationship()
    salesman: Mapped[Salesman | None] = relationship()
    doctor: Mapped[Doctor | None] = relationship()


class Product(Base):
    """An item the shop buys and sells (FR-MST-01, legacy PRODUCTMASTER)."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Company code (3 digits) + item number (4 digits). Only a product
    # transfer (WP05-B4) changes it, together with the company.
    code: Mapped[str] = mapped_column(String(7), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    division_id: Mapped[int | None] = mapped_column(ForeignKey("divisions.id"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    content_id: Mapped[int | None] = mapped_column(ForeignKey("contents.id"))
    tax_id: Mapped[int] = mapped_column(ForeignKey("taxes.id"))
    hsn_code: Mapped[str] = mapped_column(String(8))
    mfr: Mapped[str] = mapped_column(String(5))  # the MFR column on the bill
    packing: Mapped[str] = mapped_column(String(20), default="")
    strip_size: Mapped[int] = mapped_column(default=1)  # units in one pack
    rack_no: Mapped[str] = mapped_column(String(10), default="")
    reorder_level: Mapped[int] = mapped_column(default=0)
    no_expiry: Mapped[bool] = mapped_column(default=False)
    # Listed by the less-margin sales report (WP11-B2).
    low_margin: Mapped[bool] = mapped_column(default=False, server_default="0")
    company_own_code: Mapped[str] = mapped_column(String(15), default="")
    # The total of its batches. Changed only by stock posting (WP05-B3).
    stock: Mapped[int] = mapped_column(default=0, server_default="0")

    # Whole units carried forward by monthly closing (WP14-B2).
    opening_stock: Mapped[int] = mapped_column(default=0, server_default="0")
    last_month_opening_stock: Mapped[int] = mapped_column(default=0, server_default="0")
    two_months_ago_opening_stock: Mapped[int] = mapped_column(
        default=0, server_default="0"
    )
    last_month_sales: Mapped[int] = mapped_column(default=0, server_default="0")

    # Latest prices in rupees, set by each purchase (decision D15).
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    purchase_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    sales_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    ptr: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))

    company: Mapped[Company] = relationship()
    tax: Mapped[Tax] = relationship()


class FreeOffer(Base):
    """A dated quantity offer (FR-MST-16); company comes through the product."""

    __tablename__ = "free_offers"
    __table_args__ = (
        CheckConstraint(
            column("qualifying_quantity") > 0, name="positive_qualifying_quantity"
        ),
        CheckConstraint(column("free_quantity") > 0, name="positive_free_quantity"),
        CheckConstraint(column("ends_on") >= column("starts_on"), name="valid_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qualifying_quantity: Mapped[int]
    free_quantity: Mapped[int]
    starts_on: Mapped[dt.date]
    ends_on: Mapped[dt.date]

    product: Mapped[Product] = relationship()

    @property
    def company(self) -> Company:
        return self.product.company
