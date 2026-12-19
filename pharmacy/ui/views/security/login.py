"""Login window (FR-SEC-01). Works from the keyboard alone."""

from collections.abc import Callable

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)
from sqlalchemy.orm import Session

from pharmacy.db.models.security import User
from pharmacy.services.security import auth
from pharmacy.ui.common.forms import password_field
from pharmacy.ui.common.messages import TITLE, run_action


class LoginDialog(QDialog):
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        super().__init__()
        self.setWindowTitle(TITLE)
        self.setMinimumWidth(340)
        self._session_factory = session_factory
        self.user: User | None = None

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.username = QLineEdit()
        self.password = password_field()
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addStretch()
        for text, action in (("Log in", self.log_in), ("Exit", self.reject)):
            button = QPushButton(text)
            # Enter is handled by the fields, so no button takes it as well.
            button.setAutoDefault(False)
            button.clicked.connect(action)
            row.addWidget(button)
        layout.addLayout(row)

        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.log_in)

    def log_in(self) -> None:
        def attempt() -> None:
            with self._session_factory() as session:
                self.user = auth.login(
                    session, self.username.text(), self.password.text()
                )

        if run_action(self, attempt):
            self.accept()
        else:
            self.password.clear()
            self.password.setFocus()
