"""Product transfer log (WP05-B4, FR-STK-04).

Revision ID: wp05_product_transfers
Revises: wp05_stock_movements
Create Date: 2026-12-12 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp05_product_transfers"
down_revision: str | Sequence[str] | None = "wp05_stock_movements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "product_transfers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("old_code", sa.String(length=7), nullable=False),
        sa.Column("new_code", sa.String(length=7), nullable=False),
        sa.Column("transferred_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_transfers_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_transfers")),
    )
    op.create_index(
        op.f("ix_product_transfers_product_id"), "product_transfers", ["product_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_product_transfers_product_id"), table_name="product_transfers"
    )
    op.drop_table("product_transfers")
