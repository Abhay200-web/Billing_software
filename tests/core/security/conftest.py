"""Fixtures for the security tests."""

import pytest

from pharmacy.db.models.security import User
from pharmacy.services.security import passwords
from pharmacy.services.security.users import create_first_administrator

ADMIN_PASSWORD = "admin-pass"
USER_PASSWORD = "user-pass"


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch):
    """Production hashing takes about half a second; tests use fewer rounds."""
    monkeypatch.setattr(passwords, "ITERATIONS", 1_000)


@pytest.fixture
def admin(migrated_session) -> User:
    return create_first_administrator(migrated_session, "admin", ADMIN_PASSWORD)
