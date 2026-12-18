"""WP14-B8 / WP14-T1: restore from Google Drive using the fake Drive only."""

from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound, SendFailed
from pharmacy.db.backup import database_path
from pharmacy.db.models.security import User
from pharmacy.services.backup import gdrive
from tests.backup import test_local as local_tests
from tests.backup import test_upload as upload_tests
from tests.backup.fakes import http_error
from tests.core import conftest as core
from tests.core.billing import conftest as billing

no_live_google_or_vault = upload_tests.no_live_google_or_vault
admin, setup, start = upload_tests.admin, upload_tests.setup, upload_tests.start
user, company, details, product = core.user, core.company, core.details, core.product
add, save, hospital = billing.add, billing.save, billing.hospital
PASSWORD = upload_tests.PASSWORD
D = Decimal


def restore(session, who, setup, file_id, password=PASSWORD):
    store, oauth, _ = setup
    return gdrive.restore_from_drive(
        session, who, file_id, password, store=store, oauth=oauth
    )


@pytest.fixture
def uploaded(migrated_session, admin, setup, add, save, hospital):
    add("DRIVE", 40)
    save(2, is_cash=False, customer_id=hospital.id)
    return start(migrated_session, admin, setup).file_id


def test_drive_backup_restores_with_the_same_totals(
    migrated_session, migrated_engine, admin, setup, uploaded, save, hospital
):
    save(3, is_cash=False, customer_id=hospital.id)
    assert local_tests._totals(migrated_engine) == (2, D(525))
    result = restore(migrated_session, admin, setup, uploaded)
    assert result.restart_required
    assert result.database == database_path(migrated_engine)
    assert local_tests._file_totals(result.database) == (1, D(210))
    assert local_tests._file_totals(result.safety_copy) == (2, D(525))


def test_wrong_password_changes_nothing(
    migrated_session, migrated_engine, admin, setup, uploaded
):
    before = local_tests._totals(migrated_engine)
    with pytest.raises(InvalidInput, match="password is wrong"):
        restore(migrated_session, admin, setup, uploaded, "not the password")
    assert local_tests._totals(migrated_engine) == before
    with Session(migrated_engine) as reader:
        assert reader.get(User, admin.id) is not None


def test_list_shows_only_app_backups_newest_first(
    migrated_session, admin, setup, uploaded
):
    store, oauth, drive = setup
    drive.items["older"] = {
        **drive.items[uploaded],
        "id": "older",
        "createdTime": "2026-01-01T10:00:00Z",
    }
    drive.items["unrelated"] = {
        "id": "unrelated",
        "createdTime": "2030-01-01T00:00:00Z",
    }
    found = gdrive.list_drive_backups(migrated_session, admin, store=store, oauth=oauth)
    assert [item.file_id for item in found] == [uploaded, "older"]


def test_deleted_or_unmarked_files_cannot_be_restored(
    migrated_session, admin, setup, uploaded
):
    drive = setup[2]
    drive.items["unrelated"] = {"id": "unrelated", "size": "1", "md5Checksum": "x"}
    with pytest.raises(NotFound, match="no longer in Google Drive"):
        restore(migrated_session, admin, setup, "unrelated")
    drive.items.pop(uploaded)
    with pytest.raises(SendFailed, match="no longer in Google Drive"):
        restore(migrated_session, admin, setup, uploaded)


def test_damaged_download_is_refused_before_restore(
    migrated_session, migrated_engine, admin, setup, uploaded
):
    setup[2].content[uploaded] = setup[2].content[uploaded][:-5]
    before = local_tests._totals(migrated_engine)
    with pytest.raises(SendFailed, match="could not be verified"):
        restore(migrated_session, admin, setup, uploaded)
    assert local_tests._totals(migrated_engine) == before


def test_google_errors_are_plain_and_secret_free(
    migrated_session, admin, setup, uploaded
):
    setup[2].get_error = http_error(403)
    with pytest.raises(SendFailed, match="Google refused") as refused:
        restore(migrated_session, admin, setup, uploaded)
    assert "test-token-secret" not in str(refused.value)


def test_only_an_administrator_may_restore_or_list(migrated_session, setup, uploaded):
    clerk = User(username="sample-clerk", password_hash="test-only")
    migrated_session.add(clerk)
    migrated_session.commit()
    store, oauth, _ = setup
    with pytest.raises(NotAllowed):
        restore(migrated_session, clerk, setup, uploaded)
    with pytest.raises(NotAllowed):
        gdrive.list_drive_backups(migrated_session, clerk, store=store, oauth=oauth)
