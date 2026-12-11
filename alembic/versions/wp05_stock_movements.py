"""Stock history and product stock total (WP05-B3, BR-05).

Revision ID: wp05_stock_movements
Revises: wp05_batches
Create Date: 2026-12-11 22:04:55.939467

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp05_stock_movements"
down_revision: str | Sequence[str] | None = "wp05_batches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("change", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("reference", sa.String(length=20), nullable=False),
        sa.Column("moved_on", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "change <> 0", name=op.f("ck_stock_movements_change_not_zero")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_stock_movements_batch_id_batches"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movements")),
    )
    op.create_index(
        op.f("ix_stock_movements_batch_id"), "stock_movements", ["batch_id"]
    )
    op.create_index(
        op.f("ix_stock_movements_moved_on"), "stock_movements", ["moved_on"]
    )
    # Not in batch mode: rebuilding products would fail once batches refer to it.
    op.add_column(
        "products", sa.Column("stock", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("products", "stock")
    op.drop_index(op.f("ix_stock_movements_moved_on"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_batch_id"), table_name="stock_movements")
    op.drop_table("stock_movements")
