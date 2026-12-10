"""Declarative base and shared column types for every table.

The naming convention gives every key, index and constraint a fixed name.
SQLite cannot alter a table in place, so Alembic rebuilds the table in batch
mode, and it needs these names to find the constraints again.
"""

import datetime as dt

from sqlalchemy import DateTime, MetaData
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Date-times are local shop time, stored in SQLite as "YYYY-MM-DD HH:MM:SS"
# (NFR-DAT-03). A server database gets an ordinary date-time column.
_SQLITE_DATETIME_FORMAT = (
    "%(year)04d-%(month)02d-%(day)02d %(hour)02d:%(minute)02d:%(second)02d"
)
LocalDateTime = DateTime().with_variant(
    sqlite.DATETIME(
        storage_format=_SQLITE_DATETIME_FORMAT,
        regexp=r"(\d+)-(\d+)-(\d+) (\d+):(\d+):(\d+)",
    ),
    "sqlite",
)


def local_now() -> dt.datetime:
    """Return the shop's local time, to the second."""
    return dt.datetime.now().replace(microsecond=0)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
