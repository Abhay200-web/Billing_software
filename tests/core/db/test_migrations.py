"""WP00-3: "alembic upgrade head" creates the database in the data folder."""

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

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
