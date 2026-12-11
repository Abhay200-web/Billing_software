"""Master data: the lists that products, stock and bills pick from (WP3, WP4).

Codes are the numbers the shop types and prints. Other tables refer to a
record by its id, never by its code.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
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
