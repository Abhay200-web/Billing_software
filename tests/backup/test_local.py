"""WP14-B4: consistent local snapshots, safety copies and restart-only restore."""

import sqlite3
import stat
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from alembic import command
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, Column, Integer, MetaData, Table, inspect, select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.backup import copy_database, database_path, file_engine
from pharmacy.db.engine import create_db_engine, make_session_factory
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Setting
from pharmacy.services.backup import local
from tests.conftest import alembic_config
from tests.core import conftest as core
from tests.core.billing import conftest as billing

user, company, details, product = core.user, core.company, core.details, core.product
add, save, hospital = billing.add, billing.save, billing.hospital
D = Decimal


@pytest.fixture
def admin(migrated_session):
    admin = User(
        username="sample-admin", password_hash="test-only", is_administrator=True
    )
    migrated_session.add(admin)
    migrated_session.commit()
    return admin


@pytest.fixture
def records(add, save, hospital):
    add("BACKUP", 40)
    return save(2, is_cash=False, customer_id=hospital.id)


def _totals(engine):
    with make_session_factory(engine)() as session:
        bills = list(session.scalars(select(Bill).where(Bill.is_cancelled.is_(False))))
        return len(bills), sum((bill.net for bill in bills), D(0))


def _file_totals(path):
    engine = file_engine(path)
    try:
        return _totals(engine)
    finally:
        engine.dispose()


def _fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def test_backup_uses_settings_folder_and_includes_committed_wal_data(
    migrated_session, migrated_engine, user, records, tmp_path
):
    folder = tmp_path / "sample backups"
    migrated_session.merge(Setting(key="backup_folder", value=str(folder)))
    migrated_session.commit()
    wal = Path(str(database_path(migrated_engine)) + "-wal")
    assert wal.is_file() and wal.stat().st_size > 0
    path = local.create_local_backup(migrated_session, user)
    assert path.parent == folder
    assert path.name.startswith("backup_") and path.suffix == ".db"
    assert _file_totals(path) == (1, D(210))
    assert not Path(str(path) + "-wal").exists()
    assert list(folder.glob("*.partial")) == []
    entry = migrated_session.scalars(
        select(ActivityLog).where(ActivityLog.action == "Create local backup")
    ).one()
    assert entry.details == path.name


def test_backups_taken_in_same_second_are_distinct_and_preserve_earlier_file(
    migrated_session, user, records, monkeypatch
):
    fixed = local.local_now()
    monkeypatch.setattr(local, "local_now", lambda: fixed)
    first = local.create_local_backup(migrated_session, user)
    fingerprint = _fingerprint(first)
    second = local.create_local_backup(migrated_session, user)
    assert first != second
    assert _fingerprint(first) == fingerprint
    assert _file_totals(first) == _file_totals(second) == (1, D(210))


def test_backup_can_be_restored_into_an_empty_file(
    migrated_session, user, records, tmp_path
):
    backup = local.create_local_backup(migrated_session, user)
    destination = tmp_path / "empty" / "billing.db"
    assert not destination.exists()
    source = file_engine(backup)
    try:
        copy_database(source, destination)
    finally:
        source.dispose()
    assert _file_totals(destination) == (1, D(210))


def test_restore_recovers_old_totals_and_saves_current_database_before_replacement(
    migrated_session, migrated_engine, user, admin, records, save, hospital
):
    backup = local.create_local_backup(migrated_session, user)
    fingerprint = _fingerprint(backup)
    save(3, is_cash=False, customer_id=hospital.id)
    assert _totals(migrated_engine) == (2, D(525))
    result = local.restore_local_backup(migrated_session, admin, backup)
    assert result.restart_required
    assert result.database == database_path(migrated_engine)
    assert result.safety_copy.name.startswith("before_restore_")
    assert _file_totals(result.safety_copy) == (2, D(525))
    assert _file_totals(result.database) == (1, D(210))
    assert _fingerprint(backup) == fingerprint
    with pytest.raises(NotAllowed, match="Restart Billing Software"):
        migrated_engine.connect()
    fresh = file_engine(result.database)
    try:
        with Session(fresh) as reader:
            entry = reader.scalars(
                select(ActivityLog).where(ActivityLog.action == "Restore local backup")
            ).one()
            assert entry.username == "sample-admin"
            assert entry.details == backup.name
    finally:
        fresh.dispose()


def test_restore_can_log_administrator_who_was_created_after_backup(
    migrated_session, user, admin, records
):
    backup = local.create_local_backup(migrated_session, user)
    newer_admin = User(
        username="newer-admin", password_hash="test-only", is_administrator=True
    )
    migrated_session.add(newer_admin)
    migrated_session.commit()
    result = local.restore_local_backup(migrated_session, newer_admin, backup)
    engine = file_engine(result.database)
    try:
        with Session(engine) as reader:
            assert (
                reader.scalar(select(User).where(User.username == "newer-admin"))
                is None
            )
            entry = reader.scalars(
                select(ActivityLog).where(ActivityLog.action == "Restore local backup")
            ).one()
            assert entry.user_id is None
            assert entry.username == "newer-admin"
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("flag", "value"),
    [("is_administrator", False), ("is_active", False), ("is_locked", True)],
)
def test_restore_requires_a_current_active_unlocked_administrator(
    migrated_session, migrated_engine, user, admin, records, flag, value
):
    backup = local.create_local_backup(migrated_session, user)
    with pytest.raises(NotAllowed):
        local.restore_local_backup(migrated_session, user, backup)
    admin_id = admin.id
    with Session(migrated_engine) as other:
        other.execute(update(User).where(User.id == admin_id).values(**{flag: value}))
        other.commit()
    with pytest.raises(NotAllowed):
        local.restore_local_backup(migrated_session, admin, backup)
    assert _totals(migrated_engine) == (1, D(210))


@pytest.mark.parametrize("flushed", [False, True])
def test_pending_changes_are_preserved_and_refused_before_backup(
    migrated_session, user, records, flushed
):
    setting = Setting(key="pending-example", value="unsaved")
    migrated_session.add(setting)
    if flushed:
        migrated_session.flush()
    with pytest.raises(NotAllowed, match="Finish or cancel"):
        local.create_local_backup(migrated_session, user)
    assert migrated_session.get(Setting, setting.key) is setting
    migrated_session.rollback()
    assert migrated_session.get(Setting, setting.key) is None


def test_backup_copy_failure_cleans_partial_file_and_preserves_source(
    migrated_session, migrated_engine, user, records, monkeypatch
):
    def fail(*args):
        raise sqlite3.OperationalError("simulated backup failure")

    monkeypatch.setattr(local, "copy_database", fail)
    with pytest.raises(InvalidInput, match="could not be created"):
        local.create_local_backup(migrated_session, user)
    folder = database_path(migrated_engine).parent / "backups"
    assert list(folder.iterdir()) == []
    assert _totals(migrated_engine) == (1, D(210))
    assert (
        migrated_session.scalar(
            select(ActivityLog).where(ActivityLog.action == "Create local backup")
        )
        is None
    )


def test_backup_audit_failure_removes_published_file(
    migrated_session, migrated_engine, user, records, monkeypatch
):
    def fail(*args):
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(local.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        local.create_local_backup(migrated_session, user)
    assert list((database_path(migrated_engine).parent / "backups").iterdir()) == []
    assert _totals(migrated_engine) == (1, D(210))


@pytest.mark.parametrize(
    "kind", ["missing", "text", "other_sqlite", "unknown_revision"]
)
def test_invalid_backup_is_rejected_without_replacing_current_data(
    migrated_session, migrated_engine, user, admin, records, tmp_path, kind
):
    selected = tmp_path / f"{kind}.db"
    if kind == "text":
        selected.write_text("not a SQLite database", encoding="utf-8")
    elif kind == "other_sqlite":
        engine = file_engine(selected)
        try:
            Table("sample", MetaData(), Column("id", Integer, primary_key=True)).create(
                engine
            )
        finally:
            engine.dispose()
    elif kind == "unknown_revision":
        selected = local.create_local_backup(migrated_session, user)
        engine = file_engine(selected)
        try:
            with engine.begin() as connection:
                version = Table("alembic_version", MetaData(), autoload_with=connection)
                connection.execute(
                    update(version).values(version_num="unrecognized-future-version")
                )
        finally:
            engine.dispose()
    fingerprint = _fingerprint(selected) if selected.exists() else None
    with pytest.raises(InvalidInput, match="could not be restored"):
        local.restore_local_backup(migrated_session, admin, selected)
    assert _totals(migrated_engine) == (1, D(210))
    if fingerprint is not None:
        assert _fingerprint(selected) == fingerprint
    assert list(database_path(migrated_engine).parent.glob(".billing-restore-*")) == []


def test_current_database_cannot_be_selected_as_its_own_backup(
    migrated_session, migrated_engine, admin, records
):
    with pytest.raises(InvalidInput, match="different from the current database"):
        local.restore_local_backup(
            migrated_session, admin, database_path(migrated_engine)
        )
    assert _totals(migrated_engine) == (1, D(210))


def test_restore_refuses_other_open_connections_and_can_retry_after_they_close(
    migrated_session, migrated_engine, user, admin, records
):
    backup = local.create_local_backup(migrated_session, user)
    connection = migrated_engine.connect()
    try:
        with pytest.raises(NotAllowed, match="Close the other database"):
            local.restore_local_backup(migrated_session, admin, backup)
        assert not connection.closed
        assert _totals(migrated_engine) == (1, D(210))
    finally:
        connection.close()
    result = local.restore_local_backup(migrated_session, admin, backup)
    assert _file_totals(result.database) == (1, D(210))


def test_safety_copy_failure_prevents_restore_and_unlocks_original_engine(
    migrated_session, migrated_engine, user, admin, records, save, hospital, monkeypatch
):
    backup = local.create_local_backup(migrated_session, user)
    save(3, is_cash=False, customer_id=hospital.id)

    def fail(*args):
        raise PermissionError("simulated disk failure")

    monkeypatch.setattr(local, "_snapshot", fail)
    with pytest.raises(InvalidInput, match="could not be restored"):
        local.restore_local_backup(migrated_session, admin, backup)
    assert _totals(migrated_engine) == (2, D(525))


def test_replacement_failure_retains_original_and_safety_copy(
    migrated_session, migrated_engine, user, admin, records, save, hospital, monkeypatch
):
    backup = local.create_local_backup(migrated_session, user)
    save(3, is_cash=False, customer_id=hospital.id)
    current = database_path(migrated_engine)
    replace = Path.replace

    def fail(self, target):
        if Path(target) == current:
            raise PermissionError("simulated locked database")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(InvalidInput, match="could not be restored"):
        local.restore_local_backup(migrated_session, admin, backup)
    assert _totals(migrated_engine) == (2, D(525))
    copies = list(backup.parent.glob("before_restore_*.db"))
    assert len(copies) == 1
    assert _file_totals(copies[0]) == (2, D(525))


def test_restore_audit_failure_preserves_current_database(
    migrated_session, migrated_engine, user, admin, records, monkeypatch
):
    backup = local.create_local_backup(migrated_session, user)

    def fail(*args, **kwargs):
        raise RuntimeError("log unavailable")

    monkeypatch.setattr(local.activity, "log", fail)
    with pytest.raises(RuntimeError, match="log unavailable"):
        local.restore_local_backup(migrated_session, admin, backup)
    assert _totals(migrated_engine) == (1, D(210))


def test_older_backup_is_upgraded_in_staging_while_selected_file_is_preserved(
    migrated_session, user, admin, records
):
    backup = local.create_local_backup(migrated_session, user)
    config = alembic_config(
        URL.create("sqlite+pysqlite", database=str(backup)).render_as_string(
            hide_password=False
        )
    )
    command.downgrade(config, "wp08_sales_returns")
    fingerprint = _fingerprint(backup)
    result = local.restore_local_backup(migrated_session, admin, backup)
    engine = file_engine(result.database)
    try:
        with engine.connect() as reader:
            assert MigrationContext.configure(reader).get_current_heads() == (
                ScriptDirectory.from_config(config).get_current_head(),
            )
            assert "expiry_claims" in inspect(reader).get_table_names()
    finally:
        engine.dispose()
    assert _file_totals(result.database) == (1, D(210))
    assert _fingerprint(backup) == fingerprint


def test_native_snapshot_refuses_same_file_or_memory_database(
    migrated_engine, tmp_path
):
    with pytest.raises(ValueError, match="different file"):
        copy_database(migrated_engine, database_path(migrated_engine))
    memory = create_db_engine("sqlite://")
    try:
        with pytest.raises(ValueError, match="file-based SQLite"):
            copy_database(memory, tmp_path / "copy.db")
    finally:
        memory.dispose()


def test_two_backups_can_run_concurrently(
    migrated_session, migrated_engine, user, records
):
    user_id = user.id

    def make():
        with Session(migrated_engine) as session:
            actor = session.get(User, user_id)
            return local.create_local_backup(session, actor)

    with ThreadPoolExecutor(max_workers=2) as pool:
        paths = list(pool.map(lambda _: make(), range(2)))
    assert paths[0] != paths[1]
    assert [_file_totals(path) for path in paths] == [(1, D(210)), (1, D(210))]


def test_restore_guard_blocks_new_background_connections_during_safety_copy(
    migrated_session, migrated_engine, user, admin, records, monkeypatch
):
    backup = local.create_local_backup(migrated_session, user)
    snapshot = local._snapshot
    attempted = []

    def guarded_snapshot(engine, folder, prefix):
        def connect():
            with (
                pytest.raises(NotAllowed, match="being restored"),
                migrated_engine.connect(),
            ):
                pass
            attempted.append(True)

        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(connect).result(timeout=10)
        return snapshot(engine, folder, prefix)

    monkeypatch.setattr(local, "_snapshot", guarded_snapshot)
    result = local.restore_local_backup(migrated_session, admin, backup)
    assert attempted == [True]
    assert _file_totals(result.database) == (1, D(210))


def test_safety_copy_includes_commits_made_after_restore_file_was_prepared(
    migrated_session, migrated_engine, user, admin, records, monkeypatch
):
    backup = local.create_local_backup(migrated_session, user)
    prepare = local.prepare_backup_for_restore

    def late_commit(selected, candidate):
        prepare(selected, candidate)
        with Session(migrated_engine) as writer:
            writer.add(Setting(key="late-commit", value="preserve in safety copy"))
            writer.commit()

    monkeypatch.setattr(local, "prepare_backup_for_restore", late_commit)
    result = local.restore_local_backup(migrated_session, admin, backup)
    for path, expected in [(result.safety_copy, True), (result.database, False)]:
        engine = file_engine(path)
        try:
            with Session(engine) as reader:
                assert (reader.get(Setting, "late-commit") is not None) == expected
        finally:
            engine.dispose()


def test_read_only_backup_can_be_restored_without_modifying_selected_file(
    migrated_session, user, admin, records
):
    backup = local.create_local_backup(migrated_session, user)
    fingerprint = _fingerprint(backup)
    backup.chmod(stat.S_IREAD)
    try:
        result = local.restore_local_backup(migrated_session, admin, backup)
        assert _file_totals(result.database) == (1, D(210))
        assert _fingerprint(backup) == fingerprint
    finally:
        backup.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_incomplete_or_truncated_backups_are_refused(
    migrated_session, migrated_engine, user, admin, records
):
    backup = local.create_local_backup(migrated_session, user)
    journal = Path(str(backup) + "-wal")
    journal.write_bytes(b"unfinished")
    with pytest.raises(InvalidInput, match="could not be restored"):
        local.restore_local_backup(migrated_session, admin, backup)
    journal.unlink()
    backup.write_bytes(backup.read_bytes()[:100])
    with pytest.raises(InvalidInput, match="could not be restored"):
        local.restore_local_backup(migrated_session, admin, backup)
    assert _totals(migrated_engine) == (1, D(210))


def test_other_sessions_uncommitted_changes_are_excluded_from_snapshot(
    migrated_session, migrated_engine, user, records, monkeypatch
):
    copy = local.copy_database
    with Session(migrated_engine) as pending:
        pending.add(Setting(key="uncommitted", value="exclude"))
        pending.flush()

        def copy_then_release_writer(engine, destination):
            copy(engine, destination)
            pending.rollback()

        monkeypatch.setattr(local, "copy_database", copy_then_release_writer)
        backup = local.create_local_backup(migrated_session, user)
    engine = file_engine(backup)
    try:
        with Session(engine) as reader:
            assert reader.get(Setting, "uncommitted") is None
    finally:
        engine.dispose()


def test_invalid_backup_folder_has_plain_error_and_preserves_source(
    migrated_session, migrated_engine, user, records, tmp_path
):
    folder = tmp_path / "not-a-folder"
    folder.write_text("sample", encoding="utf-8")
    migrated_session.merge(Setting(key="backup_folder", value=str(folder)))
    migrated_session.commit()
    with pytest.raises(InvalidInput, match="could not be created"):
        local.create_local_backup(migrated_session, user)
    assert folder.read_text(encoding="utf-8") == "sample"
    assert _totals(migrated_engine) == (1, D(210))
