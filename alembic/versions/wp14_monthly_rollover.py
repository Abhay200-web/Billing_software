"""Product figures carried forward at monthly closing.

Revision ID: wp14_monthly_rollover
Revises: wp14_drive_backups
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "wp14_monthly_rollover"
down_revision: str | Sequence[str] | None = "wp14_drive_backups"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLLOVER_COLUMNS = (
    "opening_stock",
    "last_month_opening_stock",
    "two_months_ago_opening_stock",
    "last_month_sales",
)


def upgrade() -> None:
    # Rebuilding products would fail on databases with batches and bills.
    for name in _ROLLOVER_COLUMNS:
        op.add_column(
            "products",
            sa.Column(name, sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    for name in reversed(_ROLLOVER_COLUMNS):
        op.drop_column("products", name)

    settings = sa.table("settings", sa.column("key", sa.String(100)))
    op.execute(settings.delete().where(settings.c.key == "closing.monthly_close_date"))
