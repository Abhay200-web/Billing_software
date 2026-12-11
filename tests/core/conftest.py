"""Fixtures shared by the service tests."""

import pytest
from sqlalchemy import Column, ForeignKey, Integer, Table, insert, select

from pharmacy.db.base import Base
from pharmacy.db.models.masters import Company, Product, Tax
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductDetails, create_product


@pytest.fixture
def user(migrated_session) -> User:
    """A logged-in user. Master services only need them for the activity log."""
    user = User(username="cashier", password_hash="not-a-real-hash")
    migrated_session.add(user)
    migrated_session.commit()
    return user


@pytest.fixture
def product_stand_in(migrated_engine):
    """A table that refers to every master, as products, batches and bills do.

    Returns a function that adds one row to it.
    """
    table = Table(
        "product_stand_in",
        Base.metadata,
        Column("id", Integer, primary_key=True),
        Column("company_id", ForeignKey("companies.id")),
        Column("division_id", ForeignKey("divisions.id")),
        Column("category_id", ForeignKey("categories.id")),
        Column("content_id", ForeignKey("contents.id")),
        Column("tax_id", ForeignKey("taxes.id")),
        Column("product_id", ForeignKey("products.id")),
    )
    table.create(migrated_engine)

    def add(**ids: int) -> None:
        with migrated_engine.begin() as connection:
            connection.execute(insert(table).values(**ids))

    yield add
    Base.metadata.remove(table)


@pytest.fixture
def logged(migrated_session):
    """Return the saved activity entries as (user, screen, action, details)."""

    def read() -> list[tuple[str, str, str, str]]:
        migrated_session.rollback()  # see only what was really saved
        rows = migrated_session.scalars(select(ActivityLog).order_by(ActivityLog.id))
        return [(row.username, row.screen, row.action, row.details) for row in rows]

    return read


@pytest.fixture
def company(migrated_session, user) -> Company:
    return create_company(
        migrated_session, user, "12", CompanyDetails("Sample Pharma", "SAMPLES")
    )


def tax_id(session, code: str) -> int:
    return session.scalars(select(Tax.id).where(Tax.code == code)).one()


@pytest.fixture
def details(migrated_session) -> ProductDetails:
    """The least a product needs."""
    return ProductDetails(
        name="Test Suture", tax_id=tax_id(migrated_session, "GST5"), hsn_code="30061010"
    )


@pytest.fixture
def product(migrated_session, user, company, details) -> Product:
    return create_product(migrated_session, user, company.id, "5", details)
