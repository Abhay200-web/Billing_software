"""purchase orders

Revision ID: wp06_purchase_orders
Revises: wp06_purchase_changes
Create Date: 2026-12-14 20:03:10.003616

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp06_purchase_orders"
down_revision: str | Sequence[str] | None = "wp06_purchase_changes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.CheckConstraint(
            "status IN ('OPEN', 'CANCELLED')",
            name=op.f("ck_purchase_orders_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_purchase_orders_company_id_companies"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_orders")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_purchase_orders_financial_year")
        ),
    )
    op.create_index("ix_purchase_orders_company_id", "purchase_orders", ["company_id"])
    op.create_index("ix_purchase_orders_order_date", "purchase_orders", ["order_date"])

    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("packing", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_purchase_order_lines_positive_quantity")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["purchase_orders.id"],
            name=op.f("fk_purchase_order_lines_order_id_purchase_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_purchase_order_lines_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_lines")),
        sa.UniqueConstraint(
            "order_id", "line_no", name=op.f("uq_purchase_order_lines_order_id")
        ),
    )
    op.create_index(
        "ix_purchase_order_lines_order_id", "purchase_order_lines", ["order_id"]
    )
    op.create_index(
        "ix_purchase_order_lines_product_id", "purchase_order_lines", ["product_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("purchase_order_lines")
    op.drop_table("purchase_orders")
