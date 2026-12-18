"""SQLite backup primitives used by the local backup service (WP14-B4)."""

import shutil
import sqlite3
from pathlib import Path
from time import monotonic

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, Engine, inspect

from pharmacy.db.base import Base
from pharmacy.db.engine import create_db_engine


def database_path(engine: Engine) -> Path:
    """Resolve the open application's SQLite file, without creating anything."""
    database = engine.url.database
    if (
        engine.url.get_backend_name() != "sqlite"
        or not database
        or database == ":memory:"
    ):
        raise ValueError("Local backup requires a file-based SQLite database.")
    path = Path(database).resolve()
    if not path.is_file():
        raise ValueError("The application database file was not found.")
    return path


def file_engine(path: Path) -> Engine:
    """Use the project's engine factory for every backup/staging connection."""
    return create_db_engine(URL.create("sqlite+pysqlite", database=str(path)))


def migration_config(path: Path) -> Config:
    """Find the bundled migrations and point them at a specific database file."""
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[2] / "alembic")
    )
    config.set_main_option(
        "sqlalchemy.url",
        URL.create("sqlite+pysqlite", database=str(path))
        .render_as_string(hide_password=False)
        .replace("%", "%%"),
    )
    config.attributes["configure_logger"] = False
    return config


def copy_database(source: Engine, destination: Path) -> None:
    """Take a consistent snapshot, including committed data still in the WAL."""
    original = database_path(source)
    destination = destination.resolve()
    if (
        original == destination
        or destination.exists()
        and original.samefile(destination)
    ):
        raise ValueError("A backup must use a different file from the database.")
    target = file_engine(destination)
    deadline = monotonic() + 30

    def progress(status: int, remaining: int, total: int) -> None:
        nonlocal deadline
        if status == sqlite3.SQLITE_OK:
            deadline = monotonic() + 30
        elif (
            status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
            and monotonic() > deadline
        ):
            raise TimeoutError("The database stayed busy while making the backup.")

    try:
        with source.connect() as reader, target.connect() as writer:
            reader.connection.driver_connection.backup(
                writer.connection.driver_connection,
                pages=128,
                progress=progress,
                sleep=0.05,
            )
            check_integrity(writer.connection.driver_connection)
    finally:
        target.dispose()


def prepare_backup_for_restore(selected: Path, candidate: Path) -> None:
    """Validate and migrate a private copy, preserving the selected backup file."""
    if not selected.is_file():
        raise ValueError("The selected backup file was not found.")
    if any(
        Path(str(selected) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")
    ):
        raise ValueError(
            "Choose a completed backup whose database connections are closed."
        )
    # This imports an already completed standalone artifact into staging.
    # New database backups are always made by copy_database's online API.
    with selected.open("rb") as reader, candidate.open("xb") as writer:
        shutil.copyfileobj(reader, writer)
    config = migration_config(candidate)
    scripts = ScriptDirectory.from_config(config)
    known = {revision.revision for revision in scripts.walk_revisions()}
    engine = file_engine(candidate)
    try:
        with engine.connect() as connection:
            check_integrity(connection.connection.driver_connection)
            heads = MigrationContext.configure(connection).get_current_heads()
            tables = set(inspect(connection).get_table_names())
            if (
                len(heads) != 1
                or heads[0] not in known
                or not {"users", "settings", "counters", "activity_log"}.issubset(
                    tables
                )
            ):
                raise ValueError("Choose a recognized Billing Software backup.")
    finally:
        engine.dispose()
    command.upgrade(config, "head")
    engine = file_engine(candidate)
    try:
        with engine.connect() as connection:
            check_integrity(connection.connection.driver_connection)
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            for table in Base.metadata.sorted_tables:
                if table.name not in tables or not set(table.columns.keys()).issubset(
                    column["name"] for column in inspector.get_columns(table.name)
                ):
                    raise ValueError("The backup's database schema is incomplete.")
    finally:
        engine.dispose()


def check_integrity(connection: sqlite3.Connection) -> None:
    # Like db/engine.py, SQLite maintenance requires fixed pragmas, with no input.
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("The database integrity check failed.")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("The database contains invalid references.")
