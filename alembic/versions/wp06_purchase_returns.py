"""purchase returns

Revision ID: wp06_purchase_returns
Revises: wp11_low_margin
Create Date: 2026-12-14 20:22:36.363080

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp06_purchase_returns"
down_revision: str | Sequence[str] | None = "wp11_low_margin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "purchase_returns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(length=50), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("invoice_number", sa.String(length=15), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("tax_mode", sa.String(length=10), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("gross", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("taxable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchase_headers.id"],
            name=op.f("fk_purchase_returns_purchase_id_purchase_headers"),
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_purchase_returns_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_returns")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_purchase_returns_financial_year")
        ),
    )
    with op.batch_alter_table("purchase_returns", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_purchase_returns_purchase_id"), ["purchase_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_purchase_returns_return_date"), ["return_date"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_purchase_returns_supplier_id"), ["supplier_id"], unique=False
        )

    op.create_table(
        "purchase_return_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("purchase_line_id", sa.Integer(), nullable=True),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.String(length=15), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), nullable=False),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("purchase_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sales_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("ptr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_code", sa.String(length=5), nullable=False),
        sa.Column("cgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("igst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("gross", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("taxable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "quantity >= 0 AND free_quantity >= 0 AND quantity + free_quantity > 0",
            name=op.f("ck_purchase_return_lines_positive_quantity"),
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_purchase_return_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_purchase_return_lines_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["purchase_line_id"],
            ["purchase_lines.id"],
            name=op.f("fk_purchase_return_lines_purchase_line_id_purchase_lines"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["purchase_returns.id"],
            name=op.f("fk_purchase_return_lines_return_id_purchase_returns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_return_lines")),
        sa.UniqueConstraint(
            "return_id", "line_no", name=op.f("uq_purchase_return_lines_return_id")
        ),
        sa.UniqueConstraint(
            "return_id", "purchase_line_id", name="uq_purchase_return_lines_source"
        ),
    )
    with op.batch_alter_table("purchase_return_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_purchase_return_lines_batch_id"), ["batch_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_purchase_return_lines_product_id"),
            ["product_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_purchase_return_lines_purchase_line_id"),
            ["purchase_line_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_purchase_return_lines_return_id"),
            ["return_id"],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("purchase_return_lines", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_purchase_return_lines_return_id"))
        batch_op.drop_index(batch_op.f("ix_purchase_return_lines_purchase_line_id"))
        batch_op.drop_index(batch_op.f("ix_purchase_return_lines_product_id"))
        batch_op.drop_index(batch_op.f("ix_purchase_return_lines_batch_id"))

    op.drop_table("purchase_return_lines")
    with op.batch_alter_table("purchase_returns", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_purchase_returns_supplier_id"))
        batch_op.drop_index(batch_op.f("ix_purchase_returns_return_date"))
        batch_op.drop_index(batch_op.f("ix_purchase_returns_purchase_id"))

    op.drop_table("purchase_returns")
