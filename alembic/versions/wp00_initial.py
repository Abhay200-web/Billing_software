"""Initial empty schema (WP00-3).

The starting point for every later migration. It creates no tables; Alembic
adds its own alembic_version table.

Revision ID: wp00_initial
Revises:
Create Date: 2026-12-10 20:36:54.797323

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "wp00_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
