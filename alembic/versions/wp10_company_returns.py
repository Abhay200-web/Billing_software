"""company returns and damage entries

Revision ID: wp10_company_returns
Revises: wp14_monthly_rollover
Create Date: 2026-12-19 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp10_company_returns"
down_revision: str | Sequence[str] | None = "wp14_monthly_rollover"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "company_returns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(length=50), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_company_returns_company_id_companies"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_company_returns")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_company_returns_financial_year")
        ),
    )
    with op.batch_alter_table("company_returns", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_company_returns_return_date"), ["return_date"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_company_returns_company_id"), ["company_id"], unique=False
        )

    op.create_table(
        "company_return_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("claim_line_id", sa.Integer(), nullable=True),
        sa.Column("claim_reference", sa.String(length=20), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("product_name", sa.String(length=50), nullable=False),
        sa.Column("packing", sa.String(length=15), nullable=False),
        sa.Column("batch_no", sa.String(length=15), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sgst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("igst_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "free_quantity >= 0", name=op.f("ck_company_return_lines_free_not_negative")
        ),
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_company_return_lines_positive_quantity")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_company_return_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_line_id"],
            ["expiry_claim_lines.id"],
            name=op.f("fk_company_return_lines_claim_line_id_expiry_claim_lines"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_company_return_lines_product_id_products"),
        ),
        sa.ForeignKeyConstraint(
            ["return_id"],
            ["company_returns.id"],
            name=op.f("fk_company_return_lines_return_id_company_returns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_company_return_lines")),
        sa.UniqueConstraint(
            "return_id", "line_no", name=op.f("uq_company_return_lines_return_id")
        ),
    )
    with op.batch_alter_table("company_return_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_company_return_lines_batch_id"), ["batch_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_company_return_lines_claim_line_id"),
            ["claim_line_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_company_return_lines_product_id"),
            ["product_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_company_return_lines_return_id"),
            ["return_id"],
            unique=False,
        )

    op.create_table(
        "damage_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_damage_entries")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_damage_entries_financial_year")
        ),
    )
    with op.batch_alter_table("damage_entries", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_damage_entries_entry_date"), ["entry_date"], unique=False
        )

    op.create_table(
        "damage_entry_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=False),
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
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_damage_entry_lines_positive_quantity")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name=op.f("fk_damage_entry_lines_batch_id_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"],
            ["damage_entries.id"],
            name=op.f("fk_damage_entry_lines_entry_id_damage_entries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_damage_entry_lines_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_damage_entry_lines")),
        sa.UniqueConstraint(
            "entry_id", "line_no", name=op.f("uq_damage_entry_lines_entry_id")
        ),
    )
    with op.batch_alter_table("damage_entry_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_damage_entry_lines_batch_id"), ["batch_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_damage_entry_lines_entry_id"), ["entry_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_damage_entry_lines_product_id"),
            ["product_id"],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("damage_entry_lines")
    op.drop_table("damage_entries")
    op.drop_table("company_return_lines")
    op.drop_table("company_returns")
