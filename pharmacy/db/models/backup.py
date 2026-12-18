"""Drive backup attempts and their recoverable local/remote artifacts (WP14-B6)."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from pharmacy.db.base import Base, LocalDateTime, local_now


class BackupLog(Base):
    __tablename__ = "backup_log"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending', 'succeeded', 'failed')", name="status_known"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(String(32), unique=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    local_path: Mapped[str] = mapped_column(Text)
    encrypted_path: Mapped[str] = mapped_column(Text)
    encrypted_sha256: Mapped[str] = mapped_column(String(64), default="")
    drive_file_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    drive_folder_id: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    error: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)
    completed_at: Mapped[dt.datetime | None] = mapped_column(LocalDateTime)
