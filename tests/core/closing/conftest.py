import pytest

from pharmacy.db.models.security import User


@pytest.fixture
def administrator(migrated_session):
    administrator = User(
        username="closing-admin", password_hash="test-only", is_administrator=True
    )
    migrated_session.add(administrator)
    migrated_session.commit()
    return administrator
