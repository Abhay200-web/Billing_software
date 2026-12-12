"""Application settings stored as text (FR-SET-01)."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pharmacy.db.base import Base


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
