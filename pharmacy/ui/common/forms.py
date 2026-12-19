"""A small entry form that stays open until its details are saved."""

from collections.abc import Callable

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from pharmacy.common.errors import InvalidInput
from pharmacy.ui.common.messages import run_action


class FormDialog(QDialog):
    """Add rows to ``self.form``. ``save`` runs when the user presses Save."""

    def __init__(
        self, title: str, save: Callable[[], object], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        self._save = save
        layout = QVBoxLayout(self)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def submit(self) -> None:
        if run_action(self, self._save):
            self.accept()


def password_field() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


def matching_password(password: QLineEdit, again: QLineEdit) -> str:
    if password.text() != again.text():
        raise InvalidInput("The two passwords are not the same. Type them again.")
    return password.text()
