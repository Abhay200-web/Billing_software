"""Products (WP03-B1, FR-MST-01).

Revision ID: wp03_products
Revises: wp03_taxes
Create Date: 2026-12-11 21:20:48.385008

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp03_products"
down_revision: str | Sequence[str] | None = "wp03_taxes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=7), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("division_id", sa.Integer(), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("content_id", sa.Integer(), nullable=True),
        sa.Column("tax_id", sa.Integer(), nullable=False),
        sa.Column("hsn_code", sa.String(length=8), nullable=False),
        sa.Column("mfr", sa.String(length=5), nullable=False),
        sa.Column("packing", sa.String(length=20), nullable=False),
        sa.Column("strip_size", sa.Integer(), nullable=False),
        sa.Column("rack_no", sa.String(length=10), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=False),
        sa.Column("no_expiry", sa.Boolean(), nullable=False),
        sa.Column("company_own_code", sa.String(length=15), nullable=False),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("purchase_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sales_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("ptr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_products_category_id_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_products_company_id_companies"),
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["contents.id"],
            name=op.f("fk_products_content_id_contents"),
        ),
        sa.ForeignKeyConstraint(
            ["division_id"],
            ["divisions.id"],
            name=op.f("fk_products_division_id_divisions"),
        ),
        sa.ForeignKeyConstraint(
            ["tax_id"], ["taxes.id"], name=op.f("fk_products_tax_id_taxes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("code", name=op.f("uq_products_code")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("products")
