"""Fixtures for the master data tests."""

import pytest
from sqlalchemy import Column, ForeignKey, Integer, Table, insert, select

from pharmacy.db.base import Base
from pharmacy.db.models.security import ActivityLog, User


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
