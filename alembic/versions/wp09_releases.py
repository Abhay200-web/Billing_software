"""credit days and customer releases

Revision ID: wp09_releases
Revises: wp06_purchase
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp09_releases"
down_revision: str | Sequence[str] | None = "wp06_purchase"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "customers",
        sa.Column("credit_days", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "customer_releases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("released_on", sa.Date(), nullable=False),
        sa.Column("released_by_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_releases_customer_id_customers"),
        ),
        sa.ForeignKeyConstraint(
            ["released_by_id"],
            ["users.id"],
            name=op.f("fk_customer_releases_released_by_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_releases")),
    )
    for column in ("customer_id", "released_on"):
        op.create_index(
            op.f(f"ix_customer_releases_{column}"), "customer_releases", [column]
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("customer_releases")
    with op.batch_alter_table("customers", schema=None) as batch_op:
        batch_op.drop_column("credit_days")
