"""Sales bills and their lines (WP07-B2).

Revision ID: wp07_bills
Revises: wp04_customers
Create Date: 2026-12-12 17:22:38.931630

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp07_bills"
down_revision: str | Sequence[str] | None = "wp04_customers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "bills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("is_cash", sa.Boolean(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("customer_name", sa.String(length=50), nullable=False),
        sa.Column("address_line_1", sa.String(length=50), nullable=False),
        sa.Column("address_line_2", sa.String(length=50), nullable=False),
        sa.Column("address_line_3", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=False),
        sa.Column("gstin", sa.Text(), nullable=False),
        sa.Column("salesman_id", sa.Integer(), nullable=True),
        sa.Column("route_id", sa.Integer(), nullable=True),
        sa.Column("supplied_by", sa.String(length=50), nullable=False),
        sa.Column("delivery_date", sa.Date(), nullable=True),
        sa.Column("taxable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("bill_discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rounding", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("amount_received", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_settled", sa.Boolean(), nullable=False),
        sa.Column("kfc_flag", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_bills_customer_id_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["route_id"], ["routes.id"], name=op.f("fk_bills_route_id_routes")
        ),
        sa.ForeignKeyConstraint(
            ["salesman_id"], ["salesmen.id"], name=op.f("fk_bills_salesman_id_salesmen")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bills")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_bills_financial_year")
        ),
    )
    op.create_index(op.f("ix_bills_bill_date"), "bills", ["bill_date"])
    op.create_index(op.f("ix_bills_customer_id"), "bills", ["customer_id"])

    op.create_table(
        "bill_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("batch_no", sa.String(length=15), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("hsn_code", sa.String(length=8), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), nullable=False),
        sa.Column(
            "item_discount_percent", sa.Numeric(precision=5, scale=2), nullable=False
        ),
        sa.Column("discount_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("cgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("item_discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("taxable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sgst", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["batches.id"], name=op.f("fk_bill_lines_batch_id_batches")
        ),
        sa.ForeignKeyConstraint(
            ["bill_id"],
            ["bills.id"],
            name=op.f("fk_bill_lines_bill_id_bills"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_bill_lines_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bill_lines")),
    )
    op.create_index(op.f("ix_bill_lines_batch_id"), "bill_lines", ["batch_id"])
    op.create_index(op.f("ix_bill_lines_bill_id"), "bill_lines", ["bill_id"])
    op.create_index(op.f("ix_bill_lines_product_id"), "bill_lines", ["product_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_bill_lines_product_id"), table_name="bill_lines")
    op.drop_index(op.f("ix_bill_lines_bill_id"), table_name="bill_lines")
    op.drop_index(op.f("ix_bill_lines_batch_id"), table_name="bill_lines")

    op.drop_table("bill_lines")
    op.drop_index(op.f("ix_bills_customer_id"), table_name="bills")
    op.drop_index(op.f("ix_bills_bill_date"), table_name="bills")

    op.drop_table("bills")
