"""customer master and lookup prerequisites

Revision ID: wp04_customers
Revises: wp03_stores
Create Date: 2026-12-12 16:35:34.831815

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "wp04_customers"
down_revision: str | Sequence[str] | None = "wp03_stores"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "doctors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doctors")),
        sa.UniqueConstraint("code", name=op.f("uq_doctors_code")),
    )
    op.create_table(
        "routes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_routes")),
        sa.UniqueConstraint("code", name=op.f("uq_routes_code")),
    )
    op.create_table(
        "salesmen",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_salesmen")),
        sa.UniqueConstraint("code", name=op.f("uq_salesmen_code")),
    )
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("address_line_1", sa.String(length=50), nullable=False),
        sa.Column("address_line_2", sa.String(length=50), nullable=False),
        sa.Column("address_line_3", sa.String(length=50), nullable=False),
        sa.Column("place", sa.String(length=50), nullable=False),
        sa.Column("area", sa.String(length=50), nullable=False),
        sa.Column("pincode", sa.String(length=15), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=35), nullable=False),
        sa.Column("gstin", sa.Text(), nullable=False),
        sa.Column("drug_licence_1", sa.String(length=25), nullable=False),
        sa.Column("drug_licence_2", sa.String(length=25), nullable=False),
        sa.Column("cst_number", sa.String(length=25), nullable=False),
        sa.Column("kgst_number", sa.String(length=25), nullable=False),
        sa.Column("credit_limit", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("released", sa.Boolean(), nullable=False),
        sa.Column("route_id", sa.Integer(), nullable=True),
        sa.Column("salesman_id", sa.Integer(), nullable=True),
        sa.Column("doctor_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["doctor_id"], ["doctors.id"], name=op.f("fk_customers_doctor_id_doctors")
        ),
        sa.ForeignKeyConstraint(
            ["route_id"], ["routes.id"], name=op.f("fk_customers_route_id_routes")
        ),
        sa.ForeignKeyConstraint(
            ["salesman_id"],
            ["salesmen.id"],
            name=op.f("fk_customers_salesman_id_salesmen"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("code", name=op.f("uq_customers_code")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("customers")
    op.drop_table("salesmen")
    op.drop_table("routes")
    op.drop_table("doctors")
