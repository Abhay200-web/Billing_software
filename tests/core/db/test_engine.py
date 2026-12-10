"""WP00-3: engine, data folder (D8), SQLite pragmas (SRS 6.1)."""

import re
from pathlib import Path

import pytest
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, insert, text
from sqlalchemy.exc import IntegrityError

from pharmacy.db import engine as engine_module
from pharmacy.db.engine import (
    DATA_FOLDER_ENV,
    DATA_FOLDER_NAME,
    DATABASE_FILE_NAME,
    choose_data_folder,
    create_db_engine,
    database_url,
    make_session_factory,
    suggest_data_folder,
)

FALLBACK = Path("fallback")


def test_data_folder_is_on_first_disk_that_is_not_the_windows_drive():
    folder = choose_data_folder(["C:\\", "D:\\", "E:\\"], "C:", FALLBACK)
    assert folder == Path("D:\\") / DATA_FOLDER_NAME


def test_data_folder_skips_windows_drive_whatever_its_letter_case():
    folder = choose_data_folder(["c:\\", "E:\\"], "C:", FALLBACK)
    assert folder == Path("E:\\") / DATA_FOLDER_NAME


def test_data_folder_falls_back_when_only_the_windows_drive_exists():
    folder = choose_data_folder(["C:\\"], "C:", FALLBACK)
    assert folder == FALLBACK / DATA_FOLDER_NAME


def test_data_folder_is_named_billing_software_not_after_the_client():
    assert DATA_FOLDER_NAME == "Billing Software"


def test_environment_variable_overrides_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv(DATA_FOLDER_ENV, str(tmp_path))
    assert suggest_data_folder() == tmp_path


def test_database_file_sits_in_the_data_folder(tmp_path):
    url = database_url(tmp_path)
    assert Path(url.database) == tmp_path / DATABASE_FILE_NAME


def test_engine_creates_the_missing_data_folder(data_folder, db_url):
    assert not data_folder.exists()
    engine = create_db_engine(db_url)
    try:
        with engine.connect():
            pass
    finally:
        engine.dispose()
    assert (data_folder / DATABASE_FILE_NAME).is_file()


def test_every_connection_turns_on_foreign_keys_and_wal(engine):
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_foreign_keys_are_enforced(engine):
    metadata = MetaData()
    parent = Table("parent", metadata, Column("id", Integer, primary_key=True))
    child = Table(
        "child",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("parent_id", Integer, ForeignKey("parent.id"), nullable=False),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(insert(parent).values(id=1))
        connection.execute(insert(child).values(id=1, parent_id=1))
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert(child).values(id=2, parent_id=99))


def test_failed_unit_of_work_leaves_the_database_unchanged(engine):
    metadata = MetaData()
    item = Table("item", metadata, Column("id", Integer, primary_key=True))
    metadata.create_all(engine)
    factory = make_session_factory(engine)
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(insert(item).values(id=1))
        session.execute(insert(item).values(id=1))  # duplicate key: whole unit fails
    with factory() as session:
        assert session.execute(text("SELECT count(*) FROM item")).scalar() == 0


def test_engine_code_has_no_hardcoded_drive_letter():
    repo = Path(__file__).resolve().parents[3]
    files = [Path(engine_module.__file__), repo / "alembic" / "env.py"]
    files += sorted((repo / "pharmacy" / "db").glob("*.py"))
    drive_path = re.compile(r"\b[A-Za-z]:[\\/]")
    for file in files:
        assert not drive_path.search(file.read_text(encoding="utf-8")), file
