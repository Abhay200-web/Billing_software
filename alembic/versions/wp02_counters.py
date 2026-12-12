"""Document counters by financial year (WP02-B2).

Revision ID: wp02_counters
Revises: wp15_sms
Create Date: 2026-12-12 15:19:05.754790

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp02_counters"
down_revision: str | Sequence[str] | None = "wp15_sms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "counters",
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("financial_year", sa.Integer(), nullable=False),
        sa.Column("last_number", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "last_number >= 0", name=op.f("ck_counters_last_number_nonnegative")
        ),
        sa.PrimaryKeyConstraint("name", "financial_year", name=op.f("pk_counters")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("counters")
