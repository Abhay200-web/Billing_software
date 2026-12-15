"""supplier payments

Revision ID: wp06_supplier_payments
Revises: wp06_purchase_returns
Create Date: 2026-12-14 22:29:09.724443

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp06_supplier_payments"
down_revision: str | Sequence[str] | None = "wp06_purchase_returns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "supplier_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(length=50), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cheque_number", sa.String(length=20), nullable=False),
        sa.Column("cheque_date", sa.Date(), nullable=True),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("bank_name", sa.String(length=50), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("created_at", LocalDateTime, nullable=False),
        sa.CheckConstraint(
            "mode IN ('cash', 'cheque', 'dd')",
            name=op.f("ck_supplier_payments_valid_mode"),
        ),
        sa.CheckConstraint(
            "amount > 0", name=op.f("ck_supplier_payments_positive_amount")
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_supplier_payments_account_id_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_supplier_payments_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_payments")),
        sa.UniqueConstraint(
            "financial_year", "number", name=op.f("uq_supplier_payments_financial_year")
        ),
    )
    with op.batch_alter_table("supplier_payments", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_supplier_payments_payment_date"),
            ["payment_date"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_supplier_payments_supplier_id"),
            ["supplier_id"],
            unique=False,
        )

    op.create_table(
        "supplier_payment_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "amount > 0", name=op.f("ck_supplier_payment_lines_positive_amount")
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["supplier_payments.id"],
            name=op.f("fk_supplier_payment_lines_payment_id_supplier_payments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchase_headers.id"],
            name=op.f("fk_supplier_payment_lines_purchase_id_purchase_headers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_payment_lines")),
        sa.UniqueConstraint(
            "payment_id",
            "purchase_id",
            name=op.f("uq_supplier_payment_lines_payment_id"),
        ),
    )
    with op.batch_alter_table("supplier_payment_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_supplier_payment_lines_payment_id"),
            ["payment_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_supplier_payment_lines_purchase_id"),
            ["purchase_id"],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("supplier_payment_lines", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_supplier_payment_lines_purchase_id"))
        batch_op.drop_index(batch_op.f("ix_supplier_payment_lines_payment_id"))

    op.drop_table("supplier_payment_lines")
    with op.batch_alter_table("supplier_payments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_supplier_payments_supplier_id"))
        batch_op.drop_index(batch_op.f("ix_supplier_payments_payment_date"))

    op.drop_table("supplier_payments")
