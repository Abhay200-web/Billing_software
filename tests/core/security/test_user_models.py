"""WP01-B1: users and screen access tables (FR-SEC-02, FR-SEC-04)."""

import re

import pytest
from alembic import command
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from pharmacy.db.engine import create_db_engine
from pharmacy.db.models.security import User, UserAccess
from tests.conftest import alembic_config


def make_user(username: str = "admin", **fields) -> User:
    return User(username=username, password_hash="not-a-real-hash", **fields)


def test_administrator_can_be_created_with_defaults(migrated_session):
    migrated_session.add(make_user("admin", is_administrator=True))
    migrated_session.commit()

    admin = migrated_session.scalars(select(User)).one()
    assert admin.is_administrator is True
    assert admin.is_active is True
    assert admin.failed_login_count == 0
    assert admin.created_at is not None
    assert admin.access == []


def test_new_user_is_restricted_and_active_by_default(migrated_session):
    migrated_session.add(make_user("cashier"))
    migrated_session.commit()

    user = migrated_session.scalars(select(User)).one()
    assert user.is_administrator is False
    assert user.is_active is True


def test_created_at_is_stored_as_shop_time_text(migrated_session):
    migrated_session.add(make_user())
    migrated_session.commit()

    stored = migrated_session.execute(text("SELECT created_at FROM users")).scalar()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", stored)


def test_restricted_user_gets_access_rows(migrated_session):
    user = make_user("cashier")
    user.access = [
        UserAccess(screen_code="billing"),
        UserAccess(screen_code="reports", is_allowed=False),
    ]
    migrated_session.add(user)
    migrated_session.commit()
    migrated_session.expunge_all()

    stored = migrated_session.scalars(select(User)).one()
    rows = {row.screen_code: row.is_allowed for row in stored.access}
    assert rows == {"billing": True, "reports": False}


@pytest.mark.parametrize("second_name", ["admin", "ADMIN", "Admin"])
def test_duplicate_username_is_refused_ignoring_capitals(migrated_session, second_name):
    migrated_session.add(make_user("admin"))
    migrated_session.commit()

    migrated_session.add(make_user(second_name))
    with pytest.raises(IntegrityError):
        migrated_session.commit()


def test_same_screen_twice_for_one_user_is_refused(migrated_session):
    user = make_user("cashier")
    user.access = [UserAccess(screen_code="billing"), UserAccess(screen_code="billing")]
    migrated_session.add(user)
    with pytest.raises(IntegrityError):
        migrated_session.commit()


def test_two_users_may_have_the_same_screen(migrated_session):
    for name in ("cashier", "manager"):
        user = make_user(name)
        user.access = [UserAccess(screen_code="billing")]
        migrated_session.add(user)
    migrated_session.commit()

    count = migrated_session.scalar(select(func.count()).select_from(UserAccess))
    assert count == 2


def test_access_row_for_a_missing_user_is_refused(migrated_session):
    migrated_session.add(UserAccess(user_id=999, screen_code="billing"))
    with pytest.raises(IntegrityError):
        migrated_session.commit()


def test_deleting_a_user_removes_their_access_rows(migrated_session):
    user = make_user("cashier")
    user.access = [UserAccess(screen_code="billing")]
    migrated_session.add(user)
    migrated_session.commit()

    # A plain database delete, so the database itself must cascade.
    migrated_session.execute(delete(User))
    migrated_session.commit()

    count = migrated_session.scalar(select(func.count()).select_from(UserAccess))
    assert count == 0


def test_migration_creates_both_tables(migrated_engine):
    inspector = inspect(migrated_engine)
    assert {"users", "user_access", "activity_log"} <= set(inspector.get_table_names())
    columns = {column["name"] for column in inspector.get_columns("users")}
    assert columns == {
        "id",
        "username",
        "password_hash",
        "is_active",
        "is_administrator",
        "failed_login_count",
        "is_locked",
        "created_at",
    }


def test_username_rule_survives_undoing_the_lock_migration(db_url):
    """Undoing wp01_user_lock rebuilds the table; the lower(username) index stays."""
    config = alembic_config(db_url)
    command.upgrade(config, "head")
    command.downgrade(config, "wp01_users")
    engine = create_db_engine(db_url)
    try:
        with engine.connect() as connection:
            names = connection.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'index'")
            ).scalars()
            assert "uq_users_username_lower" in set(names)
    finally:
        engine.dispose()
