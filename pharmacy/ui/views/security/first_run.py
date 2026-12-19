"""First start: choose the data folder, then create the first administrator."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session

from pharmacy.services.security import users
from pharmacy.ui.common.forms import FormDialog, matching_password, password_field


class DataFolderDialog(QDialog):
    """The folder is picked, never typed."""

    def __init__(self, suggested: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Data folder")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("The shop's records will be saved in this folder:"))
        row = QHBoxLayout()
        self.path = QLineEdit(str(suggested))
        self.path.setReadOnly(True)
        row.addWidget(self.path)
        browse = QPushButton("Choose...")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def folder(self) -> Path:
        return Path(self.path.text())

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Data folder")
        if chosen:
            self.path.setText(str(Path(chosen)))


class FirstAdministratorDialog(FormDialog):
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        super().__init__("Create the first administrator", self._create)
        self._session_factory = session_factory
        self.username = QLineEdit()
        self.password = password_field()
        self.again = password_field()
        self.form.addRow("Username", self.username)
        self.form.addRow("Password", self.password)
        self.form.addRow("Password again", self.again)

    def _create(self) -> None:
        password = matching_password(self.password, self.again)
        with self._session_factory() as session:
            users.create_first_administrator(session, self.username.text(), password)
