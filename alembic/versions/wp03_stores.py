"""Store master (WP03-B4).

Revision ID: wp03_stores
Revises: wp02_counters
Create Date: 2026-12-12 16:07:54.976828

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp03_stores"
down_revision: str | Sequence[str] | None = "wp02_counters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "stores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=5), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stores")),
        sa.UniqueConstraint("code", name=op.f("uq_stores_code")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("stores")
