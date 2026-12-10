"""Users, screen access, and the activity log (WP01, FR-SEC-02 to FR-SEC-06).

Administrators see every screen. A restricted user sees only the screens with
an allowed row in user_access. activity_log records who did what, on which
screen, and when (WP01-B3).
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pharmacy.db.base import Base, LocalDateTime, local_now


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    is_administrator: Mapped[bool] = mapped_column(default=False)
    # Wrong passwords in a row, and the lock they cause (decision D14).
    failed_login_count: Mapped[int] = mapped_column(default=0)
    is_locked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[dt.datetime] = mapped_column(LocalDateTime, default=local_now)

    access: Mapped[list[UserAccess]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


# "Admin" and "admin" are the same user.
Index("uq_users_username_lower", func.lower(User.username), unique=True)


class UserAccess(Base):
    __tablename__ = "user_access"
    __table_args__ = (UniqueConstraint("user_id", "screen_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    screen_code: Mapped[str] = mapped_column(String(50))
    is_allowed: Mapped[bool] = mapped_column(default=True)

    user: Mapped[User] = relationship(back_populates="access")


class ActivityLog(Base):
    """One key action: who, on which screen, what, and when (FR-SEC-05)."""

    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for a failed login with an unknown name. Kept if a user is deleted.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # The name as typed or as it was then, so old entries still read correctly.
    username: Mapped[str] = mapped_column(String(50))
    screen: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        LocalDateTime, default=local_now, index=True
    )
