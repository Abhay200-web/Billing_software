"""Start the app: data folder, database, login, main window (WP01-F1)."""

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog
from sqlalchemy import Engine

from pharmacy.common.errors import BusinessError
from pharmacy.common.logging_setup import configure_logging
from pharmacy.config import save_data_folder
from pharmacy.db.engine import (
    DATABASE_FILE_NAME,
    make_session_factory,
    suggest_data_folder,
)
from pharmacy.services.database import open_database
from pharmacy.services.security.users import has_users
from pharmacy.services.startup import DataState, check_data_location
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.main_window import MainWindow
from pharmacy.ui.views.security.first_run import (
    DataFolderDialog,
    FirstAdministratorDialog,
)
from pharmacy.ui.views.security.login import LoginDialog

logger = logging.getLogger(__name__)


def main() -> int:
    """Run the application and return its exit code."""
    app = QApplication(sys.argv)
    # Dialogs open and close between windows; only the main window ends a run.
    app.setQuitOnLastWindowClosed(False)
    try:
        engine = prepare_database()
        if engine is None:
            return 0
        try:
            return _run(app, engine)
        finally:
            engine.dispose()
    except BusinessError as error:
        messages.show_error(None, error.message)
    except Exception:
        logger.exception("The app could not start")
        messages.show_error(None, "The program could not start.")
    return 1


def prepare_database() -> Engine | None:
    """Find the data folder and open its database. None if the user cancels."""
    location = check_data_location()
    if location.state is DataState.READY:
        return _open(location.folder)

    if location.state is DataState.MISSING:
        # Never create an empty database here: it would look like lost records.
        messages.show_error(
            None,
            f"The shop's records were not found in {location.folder}. "
            "Choose the folder that holds them.",
        )
    while True:
        dialog = DataFolderDialog(location.folder or suggest_data_folder())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        folder = dialog.folder()
        missing = location.state is DataState.MISSING
        if missing and not (folder / DATABASE_FILE_NAME).is_file():
            messages.show_error(None, "There are no records in that folder.")
            continue
        engine = _open(folder)
        save_data_folder(folder)
        return engine


def _open(folder: Path) -> Engine:
    engine = open_database(folder)
    configure_logging(folder)
    return engine


def _run(app: QApplication, engine: Engine) -> int:
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        new_database = not has_users(session)
    if new_database:
        first = FirstAdministratorDialog(session_factory)
        if first.exec() != QDialog.DialogCode.Accepted:
            return 0

    while True:
        login = LoginDialog(session_factory)
        if login.exec() != QDialog.DialogCode.Accepted:
            return 0
        window = MainWindow(AppContext(session_factory, login.user))
        window.closed.connect(app.quit)
        window.show()
        code = app.exec()
        if not window.logged_off:
            return code
