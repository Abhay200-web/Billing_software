"""WP14-B6 normal entry points with a fake Drive API and Windows vault."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from google.auth.exceptions import RefreshError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound, SendFailed
from pharmacy.db.models.backup import BackupLog
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.db.models.settings import Setting
from pharmacy.services.backup import crypto, gdrive
from tests.backup import test_gdrive as connection_tests
from tests.backup.fakes import (
    FakeCredentialStore,
    FakeDrive,
    FakeGoogleOAuth,
    credentials,
    http_error,
)

no_live_google_or_vault = connection_tests.no_live_google_or_vault

PASSWORD = "a sample backup password"


@pytest.fixture
def admin(migrated_session):
    user = User(
        username="sample-backup-admin", password_hash="test-only", is_administrator=True
    )
    migrated_session.add(user)
    migrated_session.commit()
    return user


@pytest.fixture
def setup(migrated_session, admin, tmp_path):
    migrated_session.merge(
        Setting(key="backup_folder", value=str(tmp_path / "backups"))
    )
    migrated_session.commit()
    store, oauth, drive = FakeCredentialStore(), FakeGoogleOAuth(), FakeDrive()
    store.set_password(
        gdrive.KEYRING_SERVICE, gdrive.KEYRING_ACCOUNT, credentials().to_json()
    )
    oauth.resource = drive
    return store, oauth, drive


def start(session, user, setup):
    store, oauth, _ = setup
    return gdrive.backup_to_drive(session, user, PASSWORD, store=store, oauth=oauth)


def retry(session, user, setup, record_id):
    store, oauth, _ = setup
    return gdrive.retry_drive_backup(session, user, record_id, store=store, oauth=oauth)


def record(session):
    return session.scalars(select(BackupLog)).one()


def audit(session):
    return list(session.scalars(select(ActivityLog).order_by(ActivityLog.id)))


def test_backup_upload_download_decrypt_matches_local_bytes(
    migrated_session, admin, setup, tmp_path
):
    result = start(migrated_session, admin, setup)
    _, oauth, drive = setup
    saved = record(migrated_session)
    assert saved.status == "succeeded"
    assert saved.created_at <= saved.completed_at
    assert saved.error == ""
    assert saved.drive_file_id == result.file_id
    assert saved.encrypted_sha256 == gdrive._fingerprint(result.encrypted_backup)
    assert result.local_backup.is_file()
    assert result.encrypted_backup.is_file()
    assert drive.content[result.file_id] == result.encrypted_backup.read_bytes()
    assert drive.items["folder-1"]["name"] == "PharmacyBackups"
    assert drive.items[result.file_id]["parents"] == ["folder-1"]
    downloaded = tmp_path / "downloaded.enc"
    downloaded.write_bytes(drive.content[result.file_id])
    restored = crypto.decrypt_backup(downloaded, tmp_path / "restored.db", PASSWORD)
    assert restored.read_bytes() == result.local_backup.read_bytes()
    assert "Upload Google Drive backup" in [
        entry.action for entry in audit(migrated_session)
    ]
    assert oauth.authorizations == 0
    for entry in audit(migrated_session):
        assert PASSWORD not in entry.details


@pytest.mark.parametrize(
    "flag", ["is_administrator", "is_active", "is_locked", "deleted"]
)
@pytest.mark.parametrize("operation", ["start", "retry"])
def test_admin_permissions_are_fresh(migrated_session, admin, setup, flag, operation):
    actor_id = admin.id
    with migrated_session.bind.begin() as connection:
        statement = (
            delete(User).where(User.id == actor_id)
            if flag == "deleted"
            else update(User)
            .where(User.id == actor_id)
            .values({flag: flag == "is_locked"})
        )
        connection.execute(statement)
    with pytest.raises(NotAllowed):
        if operation == "start":
            start(migrated_session, admin, setup)
        else:
            retry(migrated_session, admin, setup, 999)
    assert list(migrated_session.scalars(select(BackupLog))) == []
    assert setup[2].calls == []


def test_password_validation_has_no_backup_or_upload(migrated_session, admin, setup):
    with pytest.raises(InvalidInput, match="Enter a password"):
        gdrive.backup_to_drive(
            migrated_session, admin, " ", store=setup[0], oauth=setup[1]
        )
    assert list(migrated_session.scalars(select(BackupLog))) == []
    assert audit(migrated_session) == []


def test_pending_changes_are_preserved(migrated_session, admin, setup):
    admin.username = "pending-name"
    with pytest.raises(InvalidInput, match="pending changes"):
        start(migrated_session, admin, setup)
    assert migrated_session.is_modified(admin)


def test_existing_explicit_transaction_is_refused(migrated_session, admin, setup):
    migrated_session.execute(
        update(User).where(User.id == admin.id).values(failed_login_count=1)
    )
    with pytest.raises(NotAllowed, match="current database changes"):
        start(migrated_session, admin, setup)
    assert setup[2].calls == []


def test_failed_upload_keeps_artifacts_and_audit_then_retry_reuses_id(
    migrated_session, admin, setup
):
    drive = setup[2]
    drive.upload_error = OSError("test-token-secret")
    with pytest.raises(SendFailed, match="local backup is available"):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    file_id = saved.drive_file_id
    assert saved.status == "failed"
    assert Path(saved.local_path).is_file() and Path(saved.encrypted_path).is_file()
    assert "test-token-secret" not in saved.error
    assert "Google Drive backup failed" in [
        entry.action for entry in audit(migrated_session)
    ]
    drive.upload_error = None
    result = retry(migrated_session, admin, setup, saved.id)
    assert result.file_id == file_id
    assert record(migrated_session).status == "succeeded"
    assert len(drive.content) == 1
    assert len([call for call in drive.calls if call[0] == "generateIds"]) == 1
    calls = len(drive.calls)
    assert retry(migrated_session, admin, setup, saved.id).file_id == file_id
    assert len(drive.calls) == calls


def test_lost_upload_response_is_reconciled(migrated_session, admin, setup):
    setup[2].lose_upload_response = True
    result = start(migrated_session, admin, setup)
    assert len(setup[2].content) == 1
    assert record(migrated_session).status == "succeeded"
    assert result.file_id in setup[2].content


def test_uncertain_upload_retry_verifies_existing_file_without_duplicate(
    migrated_session, admin, setup
):
    drive = setup[2]
    drive.lose_upload_response = True
    drive.get_error = OSError("test-token-secret")
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    assert saved.status == "failed" and len(drive.content) == 1
    drive.get_error = None
    drive.lose_upload_response = False
    result = retry(migrated_session, admin, setup, saved.id)
    assert result.file_id == saved.drive_file_id
    assert len(drive.content) == 1


def test_corrupt_remote_checksum_cannot_be_success(migrated_session, admin, setup):
    setup[2].corrupt_upload = True
    with pytest.raises(SendFailed, match="could not be verified"):
        start(migrated_session, admin, setup)
    assert record(migrated_session).status == "failed"


@pytest.mark.parametrize(
    "status, message",
    [
        (401, "expired"),
        (403, "storage space"),
        (429, "temporarily unavailable"),
        (503, "temporarily unavailable"),
        (None, "expired or was revoked"),
        ("refresh-retryable", "temporarily unavailable"),
    ],
)
def test_safe_plain_http_errors(
    migrated_session, admin, setup, status, message, caplog
):
    if status is None:
        setup[2].upload_error = RefreshError("test-token-secret")
    elif status == "refresh-retryable":
        setup[2].upload_error = RefreshError("test-token-secret", retryable=True)
    else:
        setup[2].upload_error = http_error(status)
    with pytest.raises(SendFailed, match=message) as caught:
        start(migrated_session, admin, setup)
    assert "test-token-secret" not in str(caught.value) + caplog.text
    assert "test-token-secret" not in record(migrated_session).error


def test_missing_connection_is_logged_and_local_backup_is_kept(
    migrated_session, admin, setup
):
    setup[0].values.clear()
    with pytest.raises(SendFailed, match="Connect Google Drive"):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    assert saved.status == "failed"
    assert Path(saved.local_path).is_file()
    assert setup[2].calls == []


def test_encryption_failure_keeps_local_snapshot(
    migrated_session, admin, setup, monkeypatch
):
    monkeypatch.setattr(
        crypto, "encrypt_backup", Mock(side_effect=OSError("test-token-secret"))
    )
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    assert saved.status == "failed"
    assert Path(saved.local_path).is_file()
    assert not Path(saved.encrypted_path).exists()
    assert setup[2].calls == []


def test_final_audit_failure_keeps_pending_id_for_safe_retry(
    migrated_session, admin, setup, monkeypatch
):
    original = gdrive.activity.log

    def fail_success(session, user, screen, action, details=""):
        if action == "Upload Google Drive backup":
            raise RuntimeError("audit unavailable")
        return original(session, user, screen, action, details)

    monkeypatch.setattr(gdrive.activity, "log", fail_success)
    with pytest.raises(SendFailed, match="history could not be saved"):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    assert saved.status == "pending"
    assert saved.completed_at is None and saved.drive_file_id
    assert len(setup[2].content) == 1
    monkeypatch.setattr(gdrive.activity, "log", original)
    result = retry(migrated_session, admin, setup, saved.id)
    assert result.file_id == saved.drive_file_id
    assert len(setup[2].content) == 1
    assert record(migrated_session).status == "succeeded"


def test_changed_encrypted_file_cannot_be_retried(migrated_session, admin, setup):
    setup[2].upload_error = OSError("offline")
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    Path(saved.encrypted_path).write_bytes(b"changed")
    with pytest.raises(InvalidInput, match="has changed"):
        retry(migrated_session, admin, setup, saved.id)


def test_unknown_retry_id(migrated_session, admin, setup):
    with pytest.raises(NotFound):
        retry(migrated_session, admin, setup, 999)


def test_retention_only_receives_marked_app_backups_and_follows_pages(
    migrated_session, admin, setup
):
    migrated_session.merge(Setting(key="drive_backup_retention", value="1"))
    migrated_session.commit()
    item = {
        "appProperties": gdrive.BACKUP_PROPERTIES,
        "mimeType": "application/octet-stream",
    }
    setup[2].list_pages = [
        {
            "files": [
                {**item, "id": "older-1", "createdTime": "2026-11-01T10:00:00Z"},
                {"id": "unrelated", "createdTime": "2020-01-01T00:00:00Z"},
            ],
            "nextPageToken": "1",
        },
        {
            "files": [
                {**item, "id": "newer-1", "createdTime": "2026-12-18T10:00:00Z"},
                {
                    **item,
                    "id": "trashed",
                    "createdTime": "2020-01-01T00:00:00Z",
                    "trashed": True,
                },
            ]
        },
    ]
    result = start(migrated_session, admin, setup)
    assert [item.file_id for item in result.retention_candidates] == ["older-1"]
    assert any(
        call[1].get("pageToken") == "1" for call in setup[2].calls if call[0] == "list"
    )
    assert result.warning == ""


def test_retention_failure_preserves_success(migrated_session, admin, setup):
    setup[2].list_error = OSError("offline")
    result = start(migrated_session, admin, setup)
    assert result.warning == "Backup uploaded. Older backups could not be checked."
    assert record(migrated_session).status == "succeeded"


def test_folder_reused_and_each_click_gets_a_separate_snapshot(
    migrated_session, admin, setup
):
    first, second = (
        start(migrated_session, admin, setup),
        start(migrated_session, admin, setup),
    )
    assert first.local_backup != second.local_backup
    assert first.file_id != second.file_id
    folders = [
        item
        for item in setup[2].items.values()
        if item["mimeType"] == "application/vnd.google-apps.folder"
    ]
    assert len(folders) == 1
    assert len(setup[2].content) == 2


def test_failure_cannot_downgrade_an_already_successful_backup(
    migrated_session, admin, setup
):
    result = start(migrated_session, admin, setup)
    saved = record(migrated_session)
    gdrive._finish_backup(migrated_session, admin, saved, "Concurrent failed attempt")
    migrated_session.refresh(saved)
    assert saved.status == "succeeded" and saved.error == ""
    assert saved.drive_file_id == result.file_id
    assert not any(
        entry.action == "Google Drive backup failed"
        for entry in audit(migrated_session)
    )


def test_concurrent_success_during_retry_cannot_be_reset_to_pending(
    migrated_session, admin, setup, monkeypatch
):
    drive = setup[2]
    drive.lose_upload_response = True
    drive.get_error = OSError("offline")
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    record_id, actor_id = saved.id, admin.id
    original = gdrive._fingerprint

    def completed_by_another_worker(path):
        with Session(migrated_session.bind) as other:
            gdrive._finish_backup(
                other, other.get(User, actor_id), other.get(BackupLog, record_id)
            )
        return original(path)

    monkeypatch.setattr(gdrive, "_fingerprint", completed_by_another_worker)
    calls = len(drive.calls)
    result = retry(migrated_session, admin, setup, record_id)
    assert result.file_id == saved.drive_file_id
    assert len(drive.calls) == calls
    assert record(migrated_session).status == "succeeded"


def test_duplicate_reserved_id_cannot_overwrite_another_backup(
    migrated_session, admin, setup
):
    first = start(migrated_session, admin, setup)
    setup[2].sequence = 0
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    rows = list(migrated_session.scalars(select(BackupLog).order_by(BackupLog.id)))
    assert [row.status for row in rows] == ["succeeded", "failed"]
    assert rows[0].drive_file_id == first.file_id
    assert rows[1].drive_file_id is None
    assert len(setup[2].content) == 1


def test_missing_retry_artifact_does_not_start_a_new_upload(
    migrated_session, admin, setup
):
    setup[2].upload_error = OSError("offline")
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    Path(saved.encrypted_path).unlink()
    calls = len(setup[2].calls)
    with pytest.raises(InvalidInput, match="unavailable"):
        retry(migrated_session, admin, setup, saved.id)
    assert len(setup[2].calls) == calls


def test_concurrent_reservation_keeps_the_first_saved_remote_id(
    migrated_session, admin, setup, monkeypatch
):
    store, _oauth, drive = setup
    store.values.clear()
    with pytest.raises(SendFailed):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    record_id = saved.id
    store.set_password(
        gdrive.KEYRING_SERVICE, gdrive.KEYRING_ACCOUNT, credentials().to_json()
    )
    reserve = gdrive.DriveStorage.reserve_id
    winning_id = []

    def another_worker_reserves_first(transport):
        unused = reserve(transport)
        winner = reserve(transport)
        winning_id.append(winner)
        with Session(migrated_session.bind) as other:
            other.execute(
                update(BackupLog)
                .where(BackupLog.id == record_id)
                .values(drive_file_id=winner, drive_folder_id="folder-1")
            )
            other.commit()
        return unused

    monkeypatch.setattr(
        gdrive.DriveStorage, "reserve_id", another_worker_reserves_first
    )
    result = retry(migrated_session, admin, setup, record_id)
    assert result.file_id == winning_id[0]
    assert list(drive.content) == winning_id
    assert record(migrated_session).drive_file_id == winning_id[0]


def test_failure_audit_error_keeps_pending_attempt_and_local_files(
    migrated_session, admin, setup, monkeypatch
):
    original = gdrive.activity.log
    setup[2].upload_error = OSError("offline")

    def fail_error_audit(session, user, screen, action, details=""):
        if action == "Google Drive backup failed":
            raise RuntimeError("audit unavailable")
        return original(session, user, screen, action, details)

    monkeypatch.setattr(gdrive.activity, "log", fail_error_audit)
    with pytest.raises(SendFailed, match="history could not be updated"):
        start(migrated_session, admin, setup)
    saved = record(migrated_session)
    assert saved.status == "pending"
    assert Path(saved.local_path).is_file() and Path(saved.encrypted_path).is_file()
    assert saved.drive_file_id


def seed_backups(drive, count):
    for number in range(1, count + 1):
        drive.items[f"old-{number}"] = {
            "id": f"old-{number}",
            "appProperties": gdrive.BACKUP_PROPERTIES,
            "mimeType": "application/octet-stream",
            "createdTime": f"2026-01-{number:02d}T10:00:00Z",
        }
    drive.items["unrelated"] = {
        "id": "unrelated",
        "mimeType": "application/octet-stream",
        "createdTime": "2020-01-01T00:00:00Z",
    }


def clean_up(session, user, setup):
    store, oauth, _ = setup
    return gdrive.delete_old_backups(session, user, store=store, oauth=oauth)


def test_old_backups_are_deleted_down_to_twelve(migrated_session, admin, setup):
    start(migrated_session, admin, setup)
    seed_backups(setup[2], 13)
    assert clean_up(migrated_session, admin, setup) == 2
    kept = [i for i in setup[2].items if i.startswith(("old-", "backup-"))]
    assert len(kept) == 12
    assert "old-1" not in setup[2].items
    assert "unrelated" in setup[2].items
    assert clean_up(migrated_session, admin, setup) == 0


def test_nothing_is_deleted_before_a_successful_backup(migrated_session, admin, setup):
    seed_backups(setup[2], 14)
    assert clean_up(migrated_session, admin, setup) == 0
    assert not [call for call in setup[2].calls if call[0] == "delete"]


def test_delete_failure_is_plain_and_reports_progress(migrated_session, admin, setup):
    start(migrated_session, admin, setup)
    seed_backups(setup[2], 14)
    setup[2].delete_error = http_error(403)
    with pytest.raises(SendFailed, match="Google refused") as stopped:
        clean_up(migrated_session, admin, setup)
    assert "0 old backup(s)" in str(stopped.value)
    assert "test-token-secret" not in str(stopped.value)


def test_only_an_administrator_may_delete(migrated_session, setup):
    clerk = User(username="sample-clerk", password_hash="test-only")
    migrated_session.add(clerk)
    migrated_session.commit()
    with pytest.raises(NotAllowed):
        clean_up(migrated_session, clerk, setup)
