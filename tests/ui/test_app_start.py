"""WP01-F1: what happens to the database when the app starts."""

import pytest
from alembic import command
from sqlalchemy import column, inspect, table, update

from pharmacy.common.errors import BusinessError
from pharmacy.config import save_data_folder
from pharmacy.db.backup import migration_config
from pharmacy.db.engine import DATA_FOLDER_ENV, DATABASE_FILE_NAME
from pharmacy.services.database import (
    NEWER_DATABASE_MESSAGE,
    UPGRADE_BACKUP_FOLDER,
    open_database,
)
from pharmacy.ui import app


def copies(folder):
    return list((folder / UPGRADE_BACKUP_FOLDER).glob("*.db"))


def test_new_folder_gets_a_database_and_no_copy(data_folder):
    engine = open_database(data_folder)
    assert "users" in inspect(engine).get_table_names()
    engine.dispose()
    open_database(data_folder).dispose()  # already current
    assert copies(data_folder) == []


def test_older_database_is_copied_then_upgraded(data_folder):
    open_database(data_folder).dispose()
    command.downgrade(migration_config(data_folder / DATABASE_FILE_NAME), "-1")
    open_database(data_folder).dispose()
    assert len(copies(data_folder)) == 1


def test_database_from_a_newer_app_is_refused(data_folder):
    engine = open_database(data_folder)
    version = table("alembic_version", column("version_num"))
    with engine.begin() as connection:
        connection.execute(update(version).values(version_num="from_the_future"))
    engine.dispose()
    with pytest.raises(BusinessError) as error:
        open_database(data_folder)
    assert error.value.message == NEWER_DATABASE_MESSAGE


def test_missing_folder_creates_nothing(qtbot, tmp_path, monkeypatch, shown):
    monkeypatch.delenv(DATA_FOLDER_ENV, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "profile"))
    moved = tmp_path / "moved-away"
    save_data_folder(moved)  # saved location, but no database in it
    monkeypatch.setattr(app.DataFolderDialog, "exec", lambda self: 0)  # cancel

    assert app.prepare_database() is None
    assert "not found" in shown[-1]
    assert not (moved / DATABASE_FILE_NAME).exists()
