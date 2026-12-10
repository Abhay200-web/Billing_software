"""Log file for the application (WP01-B3).

Every log line, including errors, goes to ``<data folder>\\logs\\billing.log``.
At 1 MB the file is rotated, and the last 5 old files are kept.
Call ``configure_logging`` once when the app starts.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FOLDER_NAME = "logs"
LOG_FILE_NAME = "billing.log"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 5
HANDLER_NAME = "billing-file"


def configure_logging(data_folder: Path, level: int = logging.INFO) -> Path:
    """Send log lines to the log file in the data folder. Return its path.

    Safe to call again: the previous file handler is replaced, not doubled.
    """
    folder = data_folder / LOG_FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / LOG_FILE_NAME

    root = logging.getLogger()
    remove_log_file_handler()
    handler = RotatingFileHandler(
        path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"
        )
    )
    root.addHandler(handler)
    root.setLevel(level)
    return path


def remove_log_file_handler() -> None:
    """Close and remove the log file handler, if there is one."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler.get_name() == HANDLER_NAME:
            root.removeHandler(handler)
            handler.close()
