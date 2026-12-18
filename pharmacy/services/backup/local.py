"""Local SQLite backup and administrator restore (WP14-B4, FR-BKP-01/02/07).

Restore closes the supplied session and disposes its engine's connections.
After success that engine refuses further checkouts, requiring a restart.
"""

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
from uuid import uuid4

from sqlalchemy import Engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.backup import (
    copy_database,
    database_path,
    file_engine,
    prepare_backup_for_restore,
)
from pharmacy.db.base import local_now
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services import settings
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator

logger = logging.getLogger(__name__)
_FILE_ERRORS = (OSError, ValueError, TimeoutError, sqlite3.Error, SQLAlchemyError)


@dataclass(frozen=True)
class RestoreResult:
    database: Path
    safety_copy: Path
    restart_required: bool = True


def create_local_backup(session: Session, user: User) -> Path:
    """Publish a timestamped snapshot in Settings' backup folder and log it."""
    engine = session.get_bind().engine
    backup = None
    complete = False
    try:
        database_path(engine)
        require_clean_session(session)
        folder = _backup_folder(session)
        backup = _snapshot(engine, folder, "backup")
        with unit_of_work(session):
            activity.log(session, user, "backup", "Create local backup", backup.name)
        complete = True
        return backup
    except _FILE_ERRORS as error:
        logger.exception("Local backup failed")
        raise InvalidInput(
            "The local backup could not be created. Check the backup folder and available disk space."
        ) from error
    finally:
        if backup is not None and not complete:
            backup.unlink(missing_ok=True)


def restore_local_backup(
    session: Session, user: User, backup_file: Path
) -> RestoreResult:
    """Restore a validated backup after closing this application's connections.

    Call with other screens/transactions closed. The returned safety copy is
    taken immediately before replacement. A failed restore keeps that copy.
    """
    engine = session.get_bind().engine
    gate = _RestoreGate()
    guarded = False
    restored = False
    try:
        database = database_path(engine)
        require_clean_session(session)
        session.expire_all()
        actor = require_administrator(session, user)
        username = actor.username
        selected = Path(backup_file).resolve()
        if selected == database or selected.is_file() and selected.samefile(database):
            raise InvalidInput(
                "Choose a backup file different from the current database."
            )
        folder = _backup_folder(session)
        with TemporaryDirectory(
            prefix=".billing-restore-", dir=database.parent, ignore_cleanup_errors=True
        ) as workspace:
            candidate = Path(workspace) / database.name
            prepare_backup_for_restore(selected, candidate)
            _log_restore(candidate, username, selected.name)
            # The guard prevents new connections on other threads while we
            # close the pool, take the safety copy and replace the database.
            event.listen(engine, "checkout", gate)
            guarded = True
            session.close()
            if engine.pool.checkedout() != 0:
                raise NotAllowed(
                    "Close the other database screens or transactions, then retry the restore."
                )
            engine.dispose()
            safety_copy = _snapshot(engine, folder, "before_restore")
            engine.dispose()
            gate.owner_thread = None
            candidate.replace(database)
            restored = True
        return RestoreResult(database, safety_copy)
    except _FILE_ERRORS as error:
        logger.exception("Local restore failed")
        raise InvalidInput(
            "The local backup could not be restored. Check the selected file, close database connections and check disk space."
        ) from error
    finally:
        if guarded:
            if not restored:
                event.remove(engine, "checkout", gate)
            if restored or engine.pool.checkedout() == 0:
                engine.dispose()


def _backup_folder(session: Session) -> Path:
    folder = settings.get_path(session, "backup_folder")
    if folder is None:
        raise InvalidInput("Choose a backup folder in Settings.")
    return folder.resolve()


def require_clean_session(session: Session) -> None:
    """Refuse file maintenance while the caller has pending database writes."""
    if (
        session.new
        or session.dirty
        or session.deleted
        or (
            session.in_transaction()
            and session.connection().connection.driver_connection.in_transaction
        )
    ):
        raise NotAllowed("Finish or cancel the current database changes first.")


def _snapshot(engine: Engine, folder: Path, prefix: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"{prefix}_{local_now():%Y%m%d_%H%M%S}_{uuid4().hex}.db"
    staging = destination.with_suffix(".partial")
    staging.touch(exist_ok=False)
    try:
        if destination.exists():
            raise FileExistsError("The backup name is already in use.")
        copy_database(engine, staging)
        staging.rename(destination)
        return destination
    finally:
        staging.unlink(missing_ok=True)


def _log_restore(candidate: Path, username: str, filename: str) -> None:
    engine = file_engine(candidate)
    try:
        with make_session_factory(engine)() as session, unit_of_work(session):
            # The acting administrator may not exist in an older backup.
            activity.log(
                session,
                None,
                "backup",
                "Restore local backup",
                filename,
                username=username,
            )
    finally:
        engine.dispose()


class _RestoreGate:
    def __init__(self) -> None:
        self.owner_thread: int | None = get_ident()

    def __call__(self, connection, record, proxy) -> None:
        if self.owner_thread != get_ident():
            raise NotAllowed(
                "The database is being restored. Restart Billing Software before continuing."
            )
