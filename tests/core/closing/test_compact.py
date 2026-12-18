import pytest
from sqlalchemy import Column, Integer, MetaData, Table, Text, select

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Setting
from pharmacy.services.closing import compact


def test_compact_reclaims_pages_and_preserves_saved_data(
    migrated_session, migrated_engine, administrator, logged
):
    payload = Table(
        "disposable_payload",
        MetaData(),
        Column("id", Integer, primary_key=True),
        Column("content", Text, nullable=False),
    )
    with migrated_engine.begin() as connection:
        payload.create(connection)
        connection.execute(payload.insert().values(content="x" * 250_000))
        connection.execute(payload.delete())
        assert connection.exec_driver_sql("PRAGMA freelist_count").scalar_one() > 0

    compact.compact_database(migrated_session, administrator)

    with migrated_engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA freelist_count").scalar_one() == 0
        assert connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert connection.scalar(select(User.username)) == administrator.username
    assert logged()[-1][2] == "Compact database"


def test_compact_rejects_pending_writes(migrated_session, administrator):
    pending = Setting(key="pending", value="new")
    migrated_session.add(pending)

    with pytest.raises(NotAllowed, match="Finish or cancel"):
        compact.compact_database(migrated_session, administrator)

    assert pending in migrated_session.new


def test_compact_requires_an_administrator(migrated_session, user):
    with pytest.raises(NotAllowed, match="administrator"):
        compact.compact_database(migrated_session, user)


def test_compact_refuses_a_database_with_invalid_references(
    migrated_session, migrated_engine, administrator, logged
):
    with migrated_engine.connect().execution_options(
        isolation_level="AUTOCOMMIT"
    ) as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql(
                "INSERT INTO user_access (user_id, screen_code, is_allowed) "
                "VALUES (0, 'test', 1)"
            )
        finally:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    before = logged()

    with pytest.raises(InvalidInput, match="invalid references"):
        compact.compact_database(migrated_session, administrator)

    assert logged() == before
