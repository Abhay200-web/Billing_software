"""When to remind about the Drive backup, and which old backups to remove.

WP14-B7, FR-BKP-06 and FR-BKP-08. These are the rules only: reading
backup_log and talking to Google Drive belong to the backup services.
`last_drive_backup` and `drive_reminder` read backup_log for the banner.
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pharmacy.db.models.backup import BackupLog
from pharmacy.services import settings

REMINDER_DAYS = 90


@dataclass(frozen=True)
class DriveBackup:
    """One backup file that this app created in Drive."""

    file_id: str
    created_at: dt.datetime


def reminder_message(last_backup: dt.date | None, today: dt.date) -> str | None:
    """The banner text, or None while no reminder is due.

    last_backup is the date of the last successful Drive backup, or None if
    there has never been one.
    """
    if last_backup is None:
        return "No Google Drive backup yet. Back up now?"
    if (today - last_backup).days < REMINDER_DAYS:
        return None
    date = f"{last_backup.day} {last_backup:%B %Y}"
    return f"Last Google Drive backup was on {date}. Back up now?"


def last_drive_backup(session: Session) -> dt.date | None:
    """Date of the last successful Drive backup; pending and failed ones do not count."""
    finished = session.scalar(
        select(func.max(BackupLog.completed_at)).where(BackupLog.status == "succeeded")
    )
    return None if finished is None else finished.date()


def drive_reminder(session: Session, today: dt.date) -> str | None:
    """The banner text from backup_log, or None while no reminder is due."""
    return reminder_message(last_drive_backup(session), today)


def backups_to_delete(
    session: Session, backups: Iterable[DriveBackup]
) -> list[DriveBackup]:
    """The backups beyond the number to keep in Settings. Deletes nothing.

    Pass only files this app created: nothing else in Drive may be removed.
    Call this after a successful upload, so a failed one costs no old backup.
    """
    keep = settings.get_int(session, "drive_backup_retention")
    newest_first = sorted(backups, key=lambda item: item.created_at, reverse=True)
    return newest_first[keep:]
