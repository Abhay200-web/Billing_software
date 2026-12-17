"""expiry claims

Revision ID: wp10_expiry_claims
Revises: wp08_sales_returns
Create Date: 2026-12-16 22:13:47.429486

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp10_expiry_claims"
down_revision: str | Sequence[str] | None = "wp08_sales_returns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "expiry_claims",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("claim_date", sa.Date(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(length=50), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_expiry_claims_company_id_companies"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expiry_claims")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_expiry_claims_financial_year")
        ),
    )
    with op.batch_alter_table("expiry_claims", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_expiry_claims_claim_date"), ["claim_date"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_expiry_claims_company_id"), ["company_id"], unique=False
        )

    op.create_table(
        "expiry_claim_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("claim_id", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("product_name", sa.String(length=50), nullable=False),
        sa.Column("packing", sa.String(length=15), nullable=False),
        sa.Column("batch_no", sa.String(length=15), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=50), nullable=False),
        sa.Column("is_adjusted", sa.Boolean(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_expiry_claim_lines_positive_quantity")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_expiry_claim_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["expiry_claims.id"],
            name=op.f("fk_expiry_claim_lines_claim_id_expiry_claims"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_expiry_claim_lines_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expiry_claim_lines")),
        sa.UniqueConstraint(
            "claim_id", "line_no", name=op.f("uq_expiry_claim_lines_claim_id")
        ),
    )
    with op.batch_alter_table("expiry_claim_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_expiry_claim_lines_batch_id"), ["batch_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_expiry_claim_lines_claim_id"), ["claim_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_expiry_claim_lines_product_id"), ["product_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("expiry_claim_lines", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_expiry_claim_lines_product_id"))
        batch_op.drop_index(batch_op.f("ix_expiry_claim_lines_claim_id"))
        batch_op.drop_index(batch_op.f("ix_expiry_claim_lines_batch_id"))

    op.drop_table("expiry_claim_lines")
    with op.batch_alter_table("expiry_claims", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_expiry_claims_company_id"))
        batch_op.drop_index(batch_op.f("ix_expiry_claims_claim_date"))

    op.drop_table("expiry_claims")
