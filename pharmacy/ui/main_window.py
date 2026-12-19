"""Main window: menu on the left, the chosen screen beside it (NFR-USA-02)."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pharmacy.services.security import auth
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import SCREENS, AppContext, Screen


class MainWindow(QMainWindow):
    closed = Signal()

    def __init__(
        self, context: AppContext, screens: Sequence[Screen] = SCREENS
    ) -> None:
        super().__init__()
        self.setWindowTitle(messages.TITLE)
        self.resize(1100, 700)
        self.context = context
        self.logged_off = False
        self._screens = {screen.code: screen for screen in self._allowed(screens)}

        side = QVBoxLayout()
        side.addWidget(QLabel(f"User: {context.user.username}"))
        self.menu = QListWidget()
        side.addWidget(self.menu)
        for text, action in (("Log off", self.log_off), ("Exit", self.close)):
            button = QPushButton(text)
            button.clicked.connect(action)
            side.addWidget(button)
        panel = QWidget()
        panel.setLayout(side)
        panel.setFixedWidth(220)

        self.pages = QStackedWidget()
        nothing = "Choose a screen from the menu."
        if not self._screens:
            nothing = "No screens are open to you yet. Ask an administrator."
        welcome = QLabel(nothing)
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages.addWidget(welcome)

        body = QWidget()
        layout = QHBoxLayout(body)
        layout.addWidget(panel)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(body)

        self._fill_menu()
        self.menu.currentItemChanged.connect(self._menu_changed)

    def menu_codes(self) -> list[str]:
        return list(self._screens)

    def open_screen(self, code: str) -> bool:
        """Open a fresh copy of the screen, checking access again."""
        screen = self._screens.get(code)
        if screen is None:
            return False

        if not self._may_leave():
            return False

        def build() -> None:
            if not self._may_open(screen):
                messages.show_error(self, "You may no longer open this screen.")
                return
            page = screen.factory(self.context)
            while self.pages.count() > 1:
                old = self.pages.widget(1)
                self.pages.removeWidget(old)
                old.deleteLater()
            self.pages.addWidget(page)
            self.pages.setCurrentWidget(page)

        messages.run_action(self, build)
        return True

    def _may_leave(self) -> bool:
        """Ask before throwing away what a screen has not saved."""
        unsaved = getattr(self.pages.currentWidget(), "unsaved", None)
        return not (unsaved and unsaved()) or messages.confirm(
            self, "This screen has details that are not saved. Leave it?"
        )

    def log_off(self) -> None:
        self.logged_off = True
        if not self.close():
            self.logged_off = False

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._may_leave():
            event.ignore()
            return

        def record() -> None:
            with self.context.session_factory() as session:
                auth.log_off(session, self.context.user)

        messages.run_action(self, record)
        event.accept()
        self.closed.emit()

    def _allowed(self, screens: Sequence[Screen]) -> list[Screen]:
        return [screen for screen in screens if self._may_open(screen)]

    def _may_open(self, screen: Screen) -> bool:
        with self.context.session_factory() as session:
            user = session.get(type(self.context.user), self.context.user.id)
            if user is None or (
                screen.administrator_only and not user.is_administrator
            ):
                return False
            return auth.can_open(session, user, screen.code)

    def _fill_menu(self) -> None:
        group = None
        for screen in self._screens.values():
            if screen.group != group:
                group = screen.group
                heading = QListWidgetItem(group)
                heading.setFlags(Qt.ItemFlag.NoItemFlags)
                self.menu.addItem(heading)
            item = QListWidgetItem(f"   {screen.title}")
            item.setData(Qt.ItemDataRole.UserRole, screen.code)
            self.menu.addItem(item)

    def _menu_changed(
        self, item: QListWidgetItem | None, previous: QListWidgetItem | None
    ) -> None:
        if item is None or self.open_screen(item.data(Qt.ItemDataRole.UserRole)):
            return
        self.menu.blockSignals(True)
        self.menu.setCurrentItem(previous)
        self.menu.blockSignals(False)
