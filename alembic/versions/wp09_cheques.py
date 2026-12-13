"""cheque cleared date

Revision ID: wp09_cheques
Revises: wp04_parties
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp09_cheques"
down_revision: str | Sequence[str] | None = "wp04_parties"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("receipts", sa.Column("cleared_date", sa.Date(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("receipts", schema=None) as batch_op:
        batch_op.drop_column("cleared_date")
