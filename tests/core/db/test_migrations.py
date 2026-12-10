"""WP00-3: "alembic upgrade head" creates the database in the data folder."""

import warnings

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

import pharmacy.db.models  # noqa: F401  (registers every table)
from pharmacy.db.base import Base
from pharmacy.db.engine import DATABASE_FILE_NAME, create_db_engine
from tests.conftest import alembic_config


def test_upgrade_head_creates_the_database_file(data_folder, db_url):
    command.upgrade(alembic_config(db_url), "head")
    assert (data_folder / DATABASE_FILE_NAME).is_file()


def test_upgrade_head_records_the_latest_revision(db_url):
    config = alembic_config(db_url)
    command.upgrade(config, "head")
    head = ScriptDirectory.from_config(config).get_current_head()
    engine = create_db_engine(db_url)
    try:
        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
    finally:
        engine.dispose()
    assert version == head


def test_migrations_have_a_single_head():
    config = alembic_config("sqlite://")
    assert len(ScriptDirectory.from_config(config).get_heads()) == 1


def test_downgrade_to_base_and_upgrade_again(db_url):
    config = alembic_config(db_url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = create_db_engine(db_url)
    try:
        assert "alembic_version" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_migrations_match_the_models(migrated_engine):
    """Fails when a model changes without a migration, or the other way round."""
    with migrated_engine.connect() as connection, warnings.catch_warnings():
        # SQLite cannot reflect expression indexes such as lower(username);
        # the user tests check that index by behaviour instead.
        warnings.filterwarnings("ignore", message=".*expression-based index.*")
        context = MigrationContext.configure(connection)
        differences = compare_metadata(context, Base.metadata)
    assert differences == []
