"""Shared fixtures: a temporary database for each test.

- engine, session: an empty database, for engine-level tests.
- migrated_engine, migrated_session: the real schema, built by running every
  Alembic migration. Use these for model and service tests. The migrations run
  once per test run, and each test gets its own copy of that database.
"""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pharmacy.db.engine import create_db_engine, database_url, make_session_factory

REPO_ROOT = Path(__file__).resolve().parent.parent


def alembic_config(url: str) -> Config:
    """Return an Alembic config that migrates the database at the given URL."""
    config = Config(str(REPO_ROOT / "alembic.ini"))
    # The config file format treats "%" as special; the URL escapes path characters with it.
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def data_folder(tmp_path: Path) -> Path:
    """A data folder that does not exist yet, inside the test's temp folder."""
    return tmp_path / "data"


@pytest.fixture
def db_url(data_folder: Path) -> str:
    return database_url(data_folder).render_as_string(hide_password=False)


@pytest.fixture
def engine(db_url: str) -> Iterator[Engine]:
    engine = create_db_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with make_session_factory(engine)() as session:
        yield session


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A data folder with an empty, fully migrated database. Never write to it."""
    folder = tmp_path_factory.mktemp("template")
    url = database_url(folder).render_as_string(hide_password=False)
    command.upgrade(alembic_config(url), "head")
    return folder


@pytest.fixture
def migrated_engine(
    db_url: str, data_folder: Path, migrated_template: Path
) -> Iterator[Engine]:
    shutil.copytree(migrated_template, data_folder, dirs_exist_ok=True)
    engine = create_db_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture
def migrated_session(migrated_engine: Engine) -> Iterator[Session]:
    with make_session_factory(migrated_engine)() as session:
        yield session
