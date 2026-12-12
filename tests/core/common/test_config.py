"""Remember the database folder without opening a database."""

import json
from pathlib import Path

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.config import config_path, load_data_folder, save_data_folder
from pharmacy.db import engine as engine_module


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "profile"))
    monkeypatch.delenv("BILLING_DATA_DIR", raising=False)


def test_first_run_does_not_create_files(tmp_path):
    assert load_data_folder() is None
    assert config_path() == tmp_path / "profile" / "Billing Software" / "config.json"
    assert not config_path().parent.exists()


def test_folder_survives_reload_and_database_is_not_created(tmp_path):
    folder = tmp_path / "chosen" / "Billing Software"
    save_data_folder(folder)
    assert folder.is_dir()
    assert list(folder.iterdir()) == []
    assert load_data_folder() == folder
    assert json.loads(config_path().read_text()) == {"data_folder": str(folder)}


def test_saved_location_overrides_default_suggestion(tmp_path, monkeypatch):
    folder = tmp_path / "chosen"
    save_data_folder(folder)
    monkeypatch.setattr(engine_module, "_fixed_drives", list)
    assert engine_module.suggest_data_folder() == folder


def test_development_override_has_priority_even_if_config_is_damaged(
    tmp_path, monkeypatch
):
    config_path().parent.mkdir(parents=True)
    config_path().write_text("broken", encoding="utf-8")
    monkeypatch.setenv("BILLING_DATA_DIR", str(tmp_path / "scratch"))
    assert engine_module.suggest_data_folder() == tmp_path / "scratch"


@pytest.mark.parametrize(
    "content",
    ["not json", "[]", "{}", '{"data_folder": 42}', '{"data_folder": "relative"}'],
)
def test_damaged_config_is_reported_instead_of_opening_another_database(content):
    config_path().parent.mkdir(parents=True)
    config_path().write_text(content, encoding="utf-8")
    with pytest.raises(InvalidInput):
        load_data_folder()


def test_relative_folder_is_rejected():
    with pytest.raises(InvalidInput):
        save_data_folder(Path("relative"))
    assert not config_path().exists()


def test_existing_database_is_untouched_when_saving_location(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    database = folder / "billing.db"
    database.write_bytes(b"existing database placeholder")
    save_data_folder(folder)
    assert database.read_bytes() == b"existing database placeholder"


def test_config_replace_failure_preserves_old_location(tmp_path, monkeypatch):
    old = tmp_path / "old"
    save_data_folder(old)

    def refuse_replace(self, target):
        raise PermissionError("test denied")

    monkeypatch.setattr(Path, "replace", refuse_replace)
    with pytest.raises(InvalidInput, match="Cannot save"):
        save_data_folder(tmp_path / "new")
    assert load_data_folder() == old
    assert list(config_path().parent.iterdir()) == [config_path()]


def test_folder_that_is_a_file_does_not_overwrite_configuration(tmp_path):
    save_data_folder(tmp_path / "old")
    bad = tmp_path / "file"
    bad.write_text("not a directory")
    with pytest.raises(InvalidInput):
        save_data_folder(bad)
    assert load_data_folder() == tmp_path / "old"
