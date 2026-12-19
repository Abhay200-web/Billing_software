"""Create or upgrade the database when the app starts (NFR-INS-02, WP01-F1).

A new folder gets an empty database. An older database is copied first and then
upgraded. A database made by a newer version of the app is refused.
"""

import datetime as dt
import logging
from pathlib import Path

from alembic import command
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from pharmacy.common.errors import BusinessError
from pharmacy.db.backup import copy_database, file_engine, migration_config
from pharmacy.db.engine import DATABASE_FILE_NAME

logger = logging.getLogger(__name__)

UPGRADE_BACKUP_FOLDER = "upgrade-backups"
NEWER_DATABASE_MESSAGE = (
    "These records were saved by a newer version of the program. "
    "Install the newer version to open them."
)
OPEN_FAILED_MESSAGE = (
    "The records could not be opened. Nothing was deleted. "
    "Check the data folder, or restore a backup."
)


def open_database(folder: Path) -> Engine:
    """Return an engine for the folder's database, at the latest schema."""
    path = folder / DATABASE_FILE_NAME
    try:
        existed = path.is_file()
        config = migration_config(path)
        engine = file_engine(path)
        try:
            if existed:
                _copy_before_upgrade(engine, config, folder)
            command.upgrade(config, "head")
        except BaseException:
            engine.dispose()
            raise
    except BusinessError:
        raise
    except Exception as error:
        logger.exception("Could not open the database")
        raise BusinessError(OPEN_FAILED_MESSAGE) from error
    return engine


def _copy_before_upgrade(engine: Engine, config, folder: Path) -> None:
    scripts = ScriptDirectory.from_config(config)
    with engine.connect() as connection:
        heads = set(MigrationContext.configure(connection).get_current_heads())
    if heads == set(scripts.get_heads()):
        return
    if heads - {revision.revision for revision in scripts.walk_revisions()}:
        raise BusinessError(NEWER_DATABASE_MESSAGE)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    copy = folder / UPGRADE_BACKUP_FOLDER / f"before-upgrade-{stamp}.db"
    copy_database(engine, copy)
    logger.info("Saved a copy before upgrading: %s", copy)
