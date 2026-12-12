"""Backup reminder and retention rules (WP14-B7). No Google calls."""

import datetime as dt

import pytest

from pharmacy.services import settings
from pharmacy.services.backup.reminder import (
    DriveBackup,
    backups_to_delete,
    reminder_message,
)

TODAY = dt.date(2026, 12, 12)


@pytest.mark.parametrize(("days_ago", "due"), [(0, False), (89, False), (90, True)])
def test_reminder_appears_on_day_90(days_ago, due):
    last = TODAY - dt.timedelta(days=days_ago)
    assert (reminder_message(last, TODAY) is not None) is due


def test_reminder_names_the_date_of_the_last_backup():
    assert reminder_message(dt.date(2026, 9, 2), TODAY) == (
        "Last Google Drive backup was on 2 September 2026. Back up now?"
    )


def test_reminder_when_there_has_never_been_a_backup():
    assert reminder_message(None, TODAY) == ("No Google Drive backup yet. Back up now?")


def backups(count: int) -> list[DriveBackup]:
    """File "1" is the oldest."""
    start = dt.datetime(2026, 1, 1)
    return [
        DriveBackup(str(n), start + dt.timedelta(days=n)) for n in range(1, count + 1)
    ]


def test_exactly_twelve_are_kept(migrated_session):
    assert backups_to_delete(migrated_session, backups(12)) == []
    extra = backups_to_delete(migrated_session, reversed(backups(14)))
    assert [item.file_id for item in extra] == ["2", "1"]


def test_number_to_keep_comes_from_settings(migrated_session, user):
    settings.update_settings(migrated_session, user, {"drive_backup_retention": 1})
    extra = backups_to_delete(migrated_session, backups(3))
    assert [item.file_id for item in extra] == ["2", "1"]
