"""The data folder check that runs before the database is opened (D18)."""

from pathlib import Path

import pytest

from pharmacy.config import save_data_folder
from pharmacy.services.startup import DataLocation, DataState, check_data_location


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "profile"))
    monkeypatch.delenv("BILLING_DATA_DIR", raising=False)


@pytest.fixture
def shop(tmp_path) -> Path:
    """A chosen data folder that holds a database."""
    folder = tmp_path / "shop"
    save_data_folder(folder)
    (folder / "billing.db").write_bytes(b"records")
    return folder


def test_first_run_asks_for_a_folder():
    assert check_data_location() == DataLocation(DataState.FIRST_RUN, None)


def test_folder_with_a_database_is_ready(shop):
    assert check_data_location() == DataLocation(DataState.READY, shop)


def test_renamed_folder_is_missing_and_nothing_is_created(shop, tmp_path):
    shop.rename(tmp_path / "renamed")
    assert check_data_location() == DataLocation(DataState.MISSING, shop)
    assert not shop.exists()


def test_folder_without_its_database_is_missing(shop):
    (shop / "billing.db").unlink()
    assert check_data_location().state is DataState.MISSING
    assert list(shop.iterdir()) == []


def test_drive_that_is_not_there_is_missing(shop, monkeypatch):
    def not_there(self):
        return False  # what Windows answers for any file on an absent drive

    monkeypatch.setattr(Path, "is_file", not_there)
    assert check_data_location() == DataLocation(DataState.MISSING, shop)


def test_development_override_is_ready(tmp_path, monkeypatch):
    monkeypatch.setenv("BILLING_DATA_DIR", str(tmp_path / "scratch"))
    assert check_data_location() == DataLocation(DataState.READY, tmp_path / "scratch")
    assert not (tmp_path / "scratch").exists()
