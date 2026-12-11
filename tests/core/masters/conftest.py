"""Fixtures for the master data tests."""

import pytest

from pharmacy.db.models.security import User


@pytest.fixture
def user(migrated_session) -> User:
    """A logged-in user. Master services only need them for the activity log."""
    user = User(username="cashier", password_hash="not-a-real-hash")
    migrated_session.add(user)
    migrated_session.commit()
    return user
