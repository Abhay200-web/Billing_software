"""Shared column types in pharmacy/db/base.py (NFR-DAT-03)."""

import datetime as dt

from sqlalchemy import Column, Integer, MetaData, Table, insert, select, text

from pharmacy.db.base import LocalDateTime, local_now


def test_local_datetime_is_stored_as_text_to_the_second(engine):
    metadata = MetaData()
    event = Table(
        "event",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("at", LocalDateTime),
    )
    metadata.create_all(engine)
    value = dt.datetime(2026, 12, 10, 20, 36, 54, 123456)

    with engine.begin() as connection:
        connection.execute(insert(event).values(id=1, at=value))
        stored = connection.execute(text("SELECT at FROM event")).scalar()
        read_back = connection.execute(select(event.c.at)).scalar()

    assert stored == "2026-12-10 20:36:54"
    assert read_back == dt.datetime(2026, 12, 10, 20, 36, 54)


def test_local_now_has_no_fractions_of_a_second():
    assert local_now().microsecond == 0
