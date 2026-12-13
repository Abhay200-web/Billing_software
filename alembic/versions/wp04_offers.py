"""free offers

Revision ID: wp04_offers
Revises: wp09_cheques
Create Date: 2026-12-13 14:41:14.864492

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp04_offers"
down_revision: str | Sequence[str] | None = "wp09_cheques"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "free_offers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("qualifying_quantity", sa.Integer(), nullable=False),
        sa.Column("free_quantity", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "ends_on >= starts_on", name=op.f("ck_free_offers_valid_dates")
        ),
        sa.CheckConstraint(
            "free_quantity > 0", name=op.f("ck_free_offers_positive_free_quantity")
        ),
        sa.CheckConstraint(
            "qualifying_quantity > 0",
            name=op.f("ck_free_offers_positive_qualifying_quantity"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_free_offers_product_id_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_free_offers")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("free_offers")
