"""supplier debit notes

Revision ID: wp06_supplier_debit_notes
Revises: wp13_account_transfers
Create Date: 2026-12-15 21:43:51.759024

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from pharmacy.db.base import LocalDateTime

# revision identifiers, used by Alembic.
revision: str = "wp06_supplier_debit_notes"
down_revision: str | Sequence[str] | None = "wp13_account_transfers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "supplier_debit_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("note_date", sa.Date(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=50), nullable=False),
        sa.Column("full_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("final_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            LocalDateTime,
            nullable=False,
        ),
        sa.CheckConstraint(
            "final_amount >= 0",
            name=op.f("ck_supplier_debit_notes_nonnegative_final_amount"),
        ),
        sa.CheckConstraint(
            "full_amount >= 0 AND discount >= 0 AND discount <= full_amount",
            name=op.f("ck_supplier_debit_notes_valid_amounts"),
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_supplier_debit_notes_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_debit_notes")),
        sa.UniqueConstraint(
            "financial_year",
            "number",
            name=op.f("uq_supplier_debit_notes_financial_year"),
        ),
    )
    with op.batch_alter_table("supplier_debit_notes", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_supplier_debit_notes_note_date"), ["note_date"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_supplier_debit_notes_supplier_id"),
            ["supplier_id"],
            unique=False,
        )

    op.create_table(
        "supplier_debit_note_lines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("note_id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "amount > 0", name=op.f("ck_supplier_debit_note_lines_positive_amount")
        ),
        sa.ForeignKeyConstraint(
            ["note_id"],
            ["supplier_debit_notes.id"],
            name=op.f("fk_supplier_debit_note_lines_note_id_supplier_debit_notes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchase_headers.id"],
            name=op.f("fk_supplier_debit_note_lines_purchase_id_purchase_headers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_debit_note_lines")),
        sa.UniqueConstraint(
            "note_id", "purchase_id", name=op.f("uq_supplier_debit_note_lines_note_id")
        ),
    )
    with op.batch_alter_table("supplier_debit_note_lines", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_supplier_debit_note_lines_note_id"),
            ["note_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_supplier_debit_note_lines_purchase_id"),
            ["purchase_id"],
            unique=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("supplier_debit_note_lines", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_supplier_debit_note_lines_purchase_id"))
        batch_op.drop_index(batch_op.f("ix_supplier_debit_note_lines_note_id"))

    op.drop_table("supplier_debit_note_lines")
    with op.batch_alter_table("supplier_debit_notes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_supplier_debit_notes_supplier_id"))
        batch_op.drop_index(batch_op.f("ix_supplier_debit_notes_note_date"))

    op.drop_table("supplier_debit_notes")
