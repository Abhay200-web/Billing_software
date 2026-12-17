"""sales returns

Revision ID: wp08_sales_returns
Revises: wp06_supplier_debit_notes
Create Date: 2026-12-16 21:59:19.222034

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp08_sales_returns"
down_revision: str | Sequence[str] | None = "wp06_supplier_debit_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "sales_returns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("bill_number", sa.Integer(), nullable=False),
        sa.Column("bill_financial_year", sa.Integer(), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("customer_name", sa.String(length=50), nullable=False),
        sa.Column("is_cash", sa.Boolean(), nullable=False),
        sa.Column("full_bill", sa.Boolean(), nullable=False),
        sa.Column("product_value", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.ForeignKeyConstraint(
            ["bill_id"], ["bills.id"], name=op.f("fk_sales_returns_bill_id_bills")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_sales_returns_customer_id_customers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_returns")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_sales_returns_financial_year")
        ),
    )
    with op.batch_alter_table("sales_returns", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_sales_returns_bill_id"), ["bill_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_sales_returns_customer_id"), ["customer_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_sales_returns_return_date"), ["return_date"], unique=False
        )

    op.create_table(
        "sales_return_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("bill_line_id", sa.Integer(), nullable=True),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.String(length=15), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("hsn_code", sa.String(length=8), nullable=False),
        sa.Column("cgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), nullable=False),
        sa.Column("product_value", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "quantity >= 0 AND free_quantity >= 0 AND quantity + free_quantity > 0",
            name=op.f("ck_sales_return_lines_positive_quantity"),
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_sales_return_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["bill_line_id"],
            ["bill_lines.id"],
            name=op.f("fk_sales_return_lines_bill_line_id_bill_lines"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_sales_return_lines_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["sales_returns.id"],
            name=op.f("fk_sales_return_lines_return_id_sales_returns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_return_lines")),
        sa.UniqueConstraint(
            "return_id", "bill_line_id", name="uq_sales_return_lines_source"
        ),
        sa.UniqueConstraint(
            "return_id", "line_no", name=op.f("uq_sales_return_lines_return_id")
        ),
    )
    with op.batch_alter_table("sales_return_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_sales_return_lines_batch_id"), ["batch_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_sales_return_lines_bill_line_id"),
            ["bill_line_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_sales_return_lines_product_id"), ["product_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_sales_return_lines_return_id"), ["return_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("sales_return_lines", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_sales_return_lines_return_id"))
        batch_op.drop_index(batch_op.f("ix_sales_return_lines_product_id"))
        batch_op.drop_index(batch_op.f("ix_sales_return_lines_bill_line_id"))
        batch_op.drop_index(batch_op.f("ix_sales_return_lines_batch_id"))

    op.drop_table("sales_return_lines")
    with op.batch_alter_table("sales_returns", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_sales_returns_return_date"))
        batch_op.drop_index(batch_op.f("ix_sales_returns_customer_id"))
        batch_op.drop_index(batch_op.f("ix_sales_returns_bill_id"))

    op.drop_table("sales_returns")
