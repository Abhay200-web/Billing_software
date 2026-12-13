"""Purchase cancellation and active supplier-invoice uniqueness (WP06-B2)."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "wp06_purchase_changes"
down_revision: str | Sequence[str] | None = "wp06_purchase"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Refuse existing duplicates before making any schema change; never discard data.
    headers = sa.table(
        "purchase_headers",
        sa.column("supplier_id"),
        sa.column("invoice_number"),
        sa.column("invoice_date"),
    )
    key = (
        headers.c.supplier_id,
        headers.c.invoice_number,
        sa.extract("year", headers.c.invoice_date),
    )
    duplicate = (
        op.get_bind()
        .execute(sa.select(*key).group_by(*key).having(sa.func.count() > 1).limit(1))
        .first()
    )
    if duplicate is not None:
        raise RuntimeError(
            "Resolve duplicate supplier invoices before upgrading purchase cancellation."
        )
    op.add_column(
        "purchase_headers",
        sa.Column("is_cancelled", sa.Boolean(), server_default="0", nullable=False),
    )
    # SQLite autogenerate cannot reflect expression indexes; keep this explicit.
    op.create_index(
        "uq_purchase_active_supplier_invoice",
        "purchase_headers",
        [
            "supplier_id",
            "invoice_number",
            sa.extract("year", sa.column("invoice_date")),
        ],
        unique=True,
        sqlite_where=sa.column("is_cancelled").is_(False),
        postgresql_where=sa.column("is_cancelled").is_(False),
    )


def downgrade() -> None:
    op.drop_index("uq_purchase_active_supplier_invoice", table_name="purchase_headers")
    with op.batch_alter_table("purchase_headers") as batch_op:
        batch_op.drop_column("is_cancelled")
