"""Lock flag for users (WP01-B2, decision D14).

Revision ID: wp01_user_lock
Revises: wp01_users
Create Date: 2026-12-10 22:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp01_user_lock"
down_revision: str | Sequence[str] | None = "wp01_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_USERNAME_INDEX = "uq_users_username_lower"


def upgrade() -> None:
    """Upgrade schema."""
    # A plain ADD COLUMN: batch mode would rebuild the table and lose the
    # lower(username) index, which SQLite cannot reflect.
    op.add_column(
        "users",
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Dropping a column rebuilds the SQLite table, and the rebuild cannot copy
    # the lower(username) index. Drop it first and create it again after.
    op.drop_index(_USERNAME_INDEX, table_name="users")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("is_locked")
    op.create_index(_USERNAME_INDEX, "users", [sa.text("lower(username)")], unique=True)
