"""Application settings and financial-year document counters (FR-SET-01/02)."""

from sqlalchemy import CheckConstraint, Integer, String, Text, column
from sqlalchemy.orm import Mapped, mapped_column

from pharmacy.db.base import Base


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class Counter(Base):
    """Last issued number per document series and financial-year start year."""

    __tablename__ = "counters"
    __table_args__ = (
        CheckConstraint(column("last_number") >= 0, name="last_number_nonnegative"),
    )

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    financial_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
