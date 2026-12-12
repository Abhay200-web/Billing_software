"""Database engine and session factory (WP00-3).

The database is one SQLite file in the data folder (SRS 6.1). Every SQLite
connection turns on foreign keys and WAL journal mode. All access goes through
SQLAlchemy, so a server database can replace SQLite later by changing only the
URL (decision D1).
"""

from __future__ import annotations

import logging
import os
import string
import sys
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event, make_url
from sqlalchemy.orm import Session, sessionmaker

from pharmacy.config import load_data_folder

logger = logging.getLogger(__name__)

DATA_FOLDER_NAME = "Billing Software"
DATABASE_FILE_NAME = "billing.db"
# Developers and tests can point the app at another folder with this variable.
DATA_FOLDER_ENV = "BILLING_DATA_DIR"

_DRIVE_FIXED = 3  # GetDriveTypeW: a local hard disk, not USB, CD or network


def suggest_data_folder() -> Path:
    """Return the override, saved location, or first-run suggestion (D8, D18).

    The folder is "Billing Software" on the first local disk that is not the
    Windows drive, so the data survives a Windows reinstall. A PC with only the
    Windows drive uses the user's local application data folder instead.
    Resolving the location does not create files or open a database.
    """
    override = os.environ.get(DATA_FOLDER_ENV)
    if override:
        return Path(override)
    saved = load_data_folder()
    if saved is not None:
        return saved
    fallback = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return choose_data_folder(
        fixed_drives=_fixed_drives(),
        system_drive=os.environ.get("SYSTEMDRIVE", ""),
        fallback=fallback,
    )


def choose_data_folder(
    fixed_drives: list[str], system_drive: str, fallback: Path
) -> Path:
    """Pick the data folder from the PC's local disks (D8). Pure, for tests."""
    system = system_drive.rstrip("\\/").upper()
    for drive in fixed_drives:
        if drive.rstrip("\\/").upper() != system:
            return Path(drive) / DATA_FOLDER_NAME
    return fallback / DATA_FOLDER_NAME


def _fixed_drives() -> list[str]:
    """List the local hard disks, in drive-letter order. Empty off Windows."""
    if sys.platform != "win32":
        return []
    import ctypes

    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    drives = []
    for index, letter in enumerate(string.ascii_uppercase):
        if mask & (1 << index):
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(root) == _DRIVE_FIXED:
                drives.append(root)
    return drives


def database_url(data_folder: Path) -> URL:
    """Return the SQLite URL for the database file in the given data folder."""
    return URL.create("sqlite+pysqlite", database=str(data_folder / DATABASE_FILE_NAME))


def create_db_engine(url: str | URL) -> Engine:
    """Create the engine. For SQLite, create the data folder and set pragmas."""
    url = make_url(url)
    engine = create_engine(url)
    if url.get_backend_name() == "sqlite" and url.database:
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        event.listen(engine, "connect", _set_sqlite_pragmas)
        logger.info("Database file: %s", url.database)
    return engine


def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    # PRAGMA has no SQLAlchemy expression form. These are fixed settings with
    # no user input, so the no-SQL-strings rule is not at risk here.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return the session factory services use for one unit of work each.

    Objects stay readable after commit (expire_on_commit=False), so a service
    can return what it saved without another database round trip.
    """
    return sessionmaker(bind=engine, expire_on_commit=False)
