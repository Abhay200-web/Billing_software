"""WP01-B3: the application log file in the data folder."""

import logging
from logging.handlers import RotatingFileHandler

import pytest

from pharmacy.common.logging_setup import (
    BACKUP_COUNT,
    HANDLER_NAME,
    MAX_BYTES,
    configure_logging,
    remove_log_file_handler,
)


@pytest.fixture(autouse=True)
def restore_root_logger():
    root = logging.getLogger()
    level = root.level
    yield
    remove_log_file_handler()
    root.setLevel(level)


def file_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]


def test_log_file_is_created_in_the_data_folder(tmp_path):
    path = configure_logging(tmp_path)
    assert path == tmp_path / "logs" / "billing.log"
    assert path.parent.is_dir()


def test_errors_are_written_to_the_log_file(tmp_path):
    path = configure_logging(tmp_path)
    logging.getLogger("pharmacy.test").error("printer not found")
    for handler in file_handlers():
        handler.flush()
    assert "ERROR pharmacy.test: printer not found" in path.read_text(encoding="utf-8")


def test_log_file_rotates_and_keeps_five_old_files(tmp_path):
    configure_logging(tmp_path)
    (handler,) = file_handlers()
    assert isinstance(handler, RotatingFileHandler)
    assert (handler.maxBytes, handler.backupCount) == (MAX_BYTES, BACKUP_COUNT)
    assert (MAX_BYTES, BACKUP_COUNT) == (1_000_000, 5)


def test_configuring_twice_does_not_double_the_lines(tmp_path):
    configure_logging(tmp_path)
    configure_logging(tmp_path)
    assert len(file_handlers()) == 1
