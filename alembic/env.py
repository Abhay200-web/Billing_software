"""Alembic migration environment (WP00-3).

The database URL comes from the "sqlalchemy.url" option when a caller sets it
(tests do), otherwise from the data folder in pharmacy.db.engine (decision D8).
"""

from logging.config import fileConfig

from alembic import context

import pharmacy.db.models  # noqa: F401  (registers every table on Base.metadata)
from pharmacy.db.base import Base
from pharmacy.db.engine import create_db_engine, database_url, suggest_data_folder

config = context.config

if config.config_file_name is not None and config.attributes.get(
    "configure_logger", True
):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    return database_url(suggest_data_folder()).render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    """Write the migration SQL to the console instead of running it."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations against the database."""
    engine = create_db_engine(_url())
    try:
        with engine.connect() as connection:
            # Batch mode lets Alembic change SQLite tables by rebuilding them.
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
