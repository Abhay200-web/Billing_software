"""Text messages waiting to be sent (WP15-B1, FR-INT-01).

Legacy forms: frmsms and FrmSmsSend, which kept no list and lost a message
that could not be sent.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CheckConstraint, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pharmacy.db.base import Base, LocalDateTime, local_now


class SmsMessage(Base):
    __tablename__ = "sms_messages"
    __table_args__ = (
        CheckConstraint("status in ('waiting', 'sent', 'failed')", name="status_known"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(10))  # ten digits, without +91
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="waiting", index=True)
    tries: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    sent_at: Mapped[dt.datetime | None] = mapped_column(LocalDateTime)
