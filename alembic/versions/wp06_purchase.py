"""purchase entry

Revision ID: wp06_purchase
Revises: wp04_offers
Create Date: 2026-12-13 15:58:59.765499

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp06_purchase"
down_revision: str | Sequence[str] | None = "wp04_offers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "purchase_headers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("invoice_number", sa.String(length=15), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(length=50), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("tax_mode", sa.String(length=10), nullable=False),
        sa.Column("gross", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("taxable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("igst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("other_charges", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "calculated_total", sa.Numeric(precision=12, scale=2), nullable=False
        ),
        sa.Column(
            "supplier_invoice_total", sa.Numeric(precision=12, scale=2), nullable=False
        ),
        sa.Column("rounding", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "created_at",
            LocalDateTime,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_purchase_headers_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_headers")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_purchase_headers_financial_year")
        ),
    )
    op.create_index(
        op.f("ix_purchase_headers_entry_date"), "purchase_headers", ["entry_date"]
    )
    op.create_index(
        op.f("ix_purchase_headers_supplier_id"), "purchase_headers", ["supplier_id"]
    )

    op.create_table(
        "purchase_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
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
        sa.Column("mrp_changed", sa.Boolean(), nullable=False),
        sa.Column("purchase_rate_changed", sa.Boolean(), nullable=False),
        sa.Column("sales_rate_changed", sa.Boolean(), nullable=False),
        sa.Column("ptr_changed", sa.Boolean(), nullable=False),
        sa.Column("discount_kind", sa.String(length=10), nullable=False),
        sa.Column("discount_value", sa.Numeric(precision=12, scale=2), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_purchase_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_purchase_lines_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchase_headers.id"],
            name=op.f("fk_purchase_lines_purchase_id_purchase_headers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_lines")),
        sa.UniqueConstraint(
            "purchase_id", "line_no", name=op.f("uq_purchase_lines_purchase_id")
        ),
    )
    op.create_index(op.f("ix_purchase_lines_batch_id"), "purchase_lines", ["batch_id"])
    op.create_index(
        op.f("ix_purchase_lines_product_id"), "purchase_lines", ["product_id"]
    )
    op.create_index(
        op.f("ix_purchase_lines_purchase_id"), "purchase_lines", ["purchase_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("purchase_lines")
    op.drop_table("purchase_headers")
