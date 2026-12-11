"""Tax master with the starting GST rates (WP03-B3, FR-MST-06).

Revision ID: wp03_taxes
Revises: wp03_companies
Create Date: 2026-12-11 21:30:00

"""

from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp03_taxes"
down_revision: str | Sequence[str] | None = "wp03_companies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    taxes = op.create_table(
        "taxes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=5), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("cgst_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("sgst_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("igst_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_taxes")),
        sa.UniqueConstraint("code", name=op.f("uq_taxes_code")),
    )
    # The shop starts with an empty database, so the usual rates are added
    # here. The shop can change or delete them, and add others.
    op.bulk_insert(
        taxes,
        [
            {
                "code": f"GST{rate}",
                "name": f"GST {rate}%",
                "cgst_rate": Decimal(rate) / 2,
                "sgst_rate": Decimal(rate) / 2,
                "igst_rate": Decimal(rate),
            }
            for rate in (0, 5, 18)
        ],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("taxes")
