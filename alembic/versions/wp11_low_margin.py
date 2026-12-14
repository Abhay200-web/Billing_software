"""Low-margin tick on products (WP11-B2).

Revision ID: wp11_low_margin
Revises: wp06_purchase_orders
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "wp11_low_margin"
down_revision: str | Sequence[str] | None = "wp06_purchase_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A plain ADD COLUMN: rebuilding the products table is not needed.
    op.add_column(
        "products",
        sa.Column("low_margin", sa.Boolean(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("products", "low_margin")
