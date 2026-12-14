"""WP02-B1: defaults, persistence, typing, and atomic settings changes."""

import re
from pathlib import Path

import pytest
from sqlalchemy import func, select

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.security import ActivityLog
from pharmacy.db.models.settings import Setting
from pharmacy.services import settings


def test_defaults_use_the_open_database_folder(migrated_session, data_folder):
    assert settings.get_text(migrated_session, "shop_name") == ""
    assert settings.get_text(migrated_session, "printer_mode") == "A4"
    assert settings.get_int(migrated_session, "expiry_warning_days") == 90
    assert settings.get_int(migrated_session, "urgent_expiry_days") == 30
    assert settings.get_int(migrated_session, "drive_backup_retention") == 12
    assert settings.get_text(migrated_session, "smtp_host") == "smtp.gmail.com"
    assert settings.get_int(migrated_session, "smtp_port") == 587
    assert settings.get_text(migrated_session, "smtp_user") == ""
    assert settings.get_bool(migrated_session, "cess_flag") is False
    assert settings.get_path(migrated_session, "data_folder") == data_folder
    assert (
        settings.get_path(migrated_session, "backup_folder") == data_folder / "backups"
    )
    assert (
        settings.get_path(migrated_session, "export_folder") == data_folder / "exports"
    )
    assert settings.get_path(migrated_session, "logo_path") is None
    assert migrated_session.scalar(select(func.count()).select_from(Setting)) == 0


def test_all_bill_identity_fields_are_available(migrated_session):
    for key in (
        "shop_name",
        "address_line_1",
        "address_line_2",
        "address_line_3",
        "gstin",
        "state_code",
        "phone_1",
        "phone_2",
        "drug_licence_1",
        "drug_licence_2",
        "bank_name",
        "bank_account_number",
        "ifsc",
    ):
        assert settings.get_text(migrated_session, key) == ""


def test_saved_values_survive_new_session(
    migrated_session, migrated_engine, user, tmp_path
):
    values = {
        "shop_name": " Example Pharmacy ",
        "bank_account_number": "0012345678",
        "ifsc": "EXAMPLE00001",
        "expiry_warning_days": 30,
        "cess_flag": True,
        "backup_folder": tmp_path / "custom-backup",
        "logo_path": tmp_path / "logo.png",
    }
    settings.update_settings(migrated_session, user, values)
    from sqlalchemy.orm import Session

    with Session(migrated_engine) as other:
        assert settings.get_text(other, "shop_name") == "Example Pharmacy"
        assert settings.get_text(other, "bank_account_number") == "0012345678"
        assert settings.get_text(other, "ifsc") == "EXAMPLE00001"
        assert settings.get_int(other, "expiry_warning_days") == 30
        assert settings.get_bool(other, "cess_flag") is True
        assert settings.get_path(other, "backup_folder") == tmp_path / "custom-backup"
        assert settings.get_path(other, "logo_path") == tmp_path / "logo.png"


def test_updates_existing_key_and_logs_keys_only(migrated_session, user):
    settings.update_settings(migrated_session, user, {"bank_account_number": "001234"})
    settings.update_settings(migrated_session, user, {"bank_account_number": "005678"})
    assert migrated_session.scalar(select(func.count()).select_from(Setting)) == 1
    logs = list(migrated_session.scalars(select(ActivityLog)))
    assert len(logs) == 2
    assert all(row.details == "bank_account_number" for row in logs)


@pytest.mark.parametrize("value", ["A4", "a4", " A4 ", " a4 "])
def test_printer_mode_is_saved_as_a4(migrated_session, migrated_engine, user, value):
    from sqlalchemy.orm import Session

    settings.update_settings(migrated_session, user, {"printer_mode": value})
    with Session(migrated_engine) as other:
        assert other.get(Setting, "printer_mode").value == "A4"
        assert settings.get_text(other, "printer_mode") == "A4"


@pytest.mark.parametrize("value", ["banana", "thermal", "A3", "", "   "])
def test_unsupported_printer_mode_leaves_settings_and_log_unchanged(
    migrated_session, migrated_engine, user, value
):
    from sqlalchemy.orm import Session

    settings.update_settings(
        migrated_session, user, {"shop_name": "Before", "printer_mode": "A4"}
    )
    with pytest.raises(InvalidInput, match="Only A4 printing is supported"):
        settings.update_settings(
            migrated_session, user, {"shop_name": "After", "printer_mode": value}
        )
    with Session(migrated_engine) as other:
        assert settings.get_text(other, "shop_name") == "Before"
        assert other.get(Setting, "printer_mode").value == "A4"
        assert other.scalar(select(func.count()).select_from(ActivityLog)) == 1


def test_unsupported_stored_printer_mode_is_rejected(migrated_session):
    migrated_session.add(Setting(key="printer_mode", value="thermal"))
    migrated_session.commit()
    with pytest.raises(InvalidInput, match="Only A4 printing is supported"):
        settings.get_text(migrated_session, "printer_mode")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("unknown", "value"),
        ("expiry_warning_days", -1),
        ("expiry_warning_days", 29),  # below the urgent days
        ("urgent_expiry_days", 91),  # above the short expiry days
        ("expiry_warning_days", True),
        ("expiry_warning_days", "30"),
        ("drive_backup_retention", 0),
        ("smtp_port", 0),
        ("smtp_port", 65536),
        ("cess_flag", "false"),
        ("backup_folder", "relative"),
        ("shop_name", 123),
        ("printer_mode", 123),
        ("printer_mode", None),
        ("printer_mode", True),
    ],
)
def test_invalid_updates_leave_previous_values_and_log_unchanged(
    migrated_session, user, key, value
):
    settings.update_settings(migrated_session, user, {"shop_name": "Before"})
    with pytest.raises(InvalidInput):
        settings.update_settings(
            migrated_session, user, {"shop_name": "After", key: value}
        )
    assert settings.get_text(migrated_session, "shop_name") == "Before"
    assert migrated_session.scalar(select(func.count()).select_from(ActivityLog)) == 1


def test_log_failure_rolls_back_settings(migrated_session, user, monkeypatch):
    def fail_log(*args, **kwargs):
        raise RuntimeError("test log failure")

    monkeypatch.setattr(settings.activity, "log", fail_log)
    with pytest.raises(RuntimeError):
        settings.update_settings(migrated_session, user, {"shop_name": "Not saved"})
    assert migrated_session.get(Setting, "shop_name") is None


def test_database_location_cannot_be_changed_through_database(
    migrated_session, user, tmp_path
):
    with pytest.raises(InvalidInput, match="before opening"):
        settings.update_settings(migrated_session, user, {"data_folder": tmp_path})
    assert migrated_session.get(Setting, "data_folder") is None


@pytest.mark.parametrize(
    ("getter", "key"),
    [
        (settings.get_text, "cess_flag"),
        (settings.get_int, "cess_flag"),
        (settings.get_bool, "expiry_warning_days"),
        (settings.get_path, "shop_name"),
    ],
)
def test_wrong_typed_getter_is_rejected(migrated_session, getter, key):
    with pytest.raises(InvalidInput):
        getter(migrated_session, key)


def test_invalid_stored_values_are_not_silently_replaced(migrated_session):
    migrated_session.add(Setting(key="expiry_warning_days", value="broken"))
    migrated_session.commit()
    with pytest.raises(InvalidInput):
        settings.get_int(migrated_session, "expiry_warning_days")


def test_logo_can_be_cleared(migrated_session, user, tmp_path):
    settings.update_settings(
        migrated_session, user, {"logo_path": tmp_path / "logo.png"}
    )
    settings.update_settings(migrated_session, user, {"logo_path": None})
    assert settings.get_path(migrated_session, "logo_path") is None


def test_application_has_no_hardcoded_drive_or_user_paths():
    root = Path(__file__).resolve().parents[2] / "pharmacy"
    fixed_path = re.compile(r"\b[A-Za-z]:[\\/]|/(?:Users|home)/[^/\s]+/")
    for file in root.rglob("*.py"):
        assert not fixed_path.search(file.read_text(encoding="utf-8")), file
