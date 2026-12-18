"""Drive backup history

Revision ID: wp14_drive_backups
Revises: wp10_expiry_claims
Create Date: 2026-12-18 08:56:38.744370

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp14_drive_backups"
down_revision: str | Sequence[str] | None = "wp10_expiry_claims"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "backup_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("local_path", sa.Text(), nullable=False),
        sa.Column("encrypted_path", sa.Text(), nullable=False),
        sa.Column("encrypted_sha256", sa.String(64), nullable=False),
        sa.Column("drive_file_id", sa.String(length=255), nullable=True),
        sa.Column("drive_folder_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("error", sa.String(length=255), nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.Column("completed_at", LocalDateTime, nullable=True),
        sa.CheckConstraint(
            "status in ('pending', 'succeeded', 'failed')",
            name=op.f("ck_backup_log_status_known"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_backup_log_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backup_log")),
        sa.UniqueConstraint("drive_file_id", name=op.f("uq_backup_log_drive_file_id")),
        sa.UniqueConstraint("request_id", name=op.f("uq_backup_log_request_id")),
    )
    op.create_index("ix_backup_log_status", "backup_log", ["status"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_backup_log_status", table_name="backup_log")

    op.drop_table("backup_log")
