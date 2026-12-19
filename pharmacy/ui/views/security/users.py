"""User management for administrators (FR-SEC-04, D14)."""

from collections.abc import Iterable, Sequence

from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QVBoxLayout, QWidget

from pharmacy.db.models.security import User
from pharmacy.services.security import users
from pharmacy.ui.common import messages
from pharmacy.ui.common.forms import FormDialog, matching_password, password_field
from pharmacy.ui.common.screens import SCREENS, AppContext, Screen
from pharmacy.ui.common.table_screen import TableScreen


def _yes(value: bool) -> str:
    return "Yes" if value else "No"


class ScreenBoxes(QWidget):
    """One check box for each screen a restricted user can be given."""

    def __init__(self, screens: Sequence[Screen], allowed: Iterable[str] = ()) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        allowed = set(allowed)
        self.boxes: dict[str, QCheckBox] = {}
        for screen in screens:
            if screen.administrator_only:
                continue
            box = QCheckBox(f"{screen.group}: {screen.title}")
            box.setChecked(screen.code in allowed)
            self.boxes[screen.code] = box
            layout.addWidget(box)
        if not self.boxes:
            layout.addWidget(QLabel("No screens can be given to users yet."))

    def values(self) -> dict[str, bool]:
        return {code: box.isChecked() for code, box in self.boxes.items()}


class NewUserDialog(FormDialog):
    def __init__(
        self, context: AppContext, screens: Sequence[Screen], parent: QWidget
    ) -> None:
        super().__init__("Add user", self._create, parent)
        self.context = context
        self.username = QLineEdit()
        self.password = password_field()
        self.again = password_field()
        self.administrator = QCheckBox("Administrator (sees every screen)")
        self.screens = ScreenBoxes(screens)
        self.administrator.toggled.connect(self.screens.setDisabled)
        self.form.addRow("Username", self.username)
        self.form.addRow("Password", self.password)
        self.form.addRow("Password again", self.again)
        self.form.addRow("", self.administrator)
        self.form.addRow("Screens", self.screens)

    def _create(self) -> None:
        password = matching_password(self.password, self.again)
        chosen = [code for code, on in self.screens.values().items() if on]
        with self.context.session_factory() as session:
            users.create_user(
                session,
                self.context.user,
                self.username.text(),
                password,
                is_administrator=self.administrator.isChecked(),
                screens=chosen,
            )


class PasswordDialog(FormDialog):
    def __init__(self, context: AppContext, user: User, parent: QWidget) -> None:
        super().__init__(f"New password for {user.username}", self._change, parent)
        self.context = context
        self.user_id = user.id
        self.password = password_field()
        self.again = password_field()
        self.form.addRow("New password", self.password)
        self.form.addRow("Password again", self.again)

    def _change(self) -> None:
        password = matching_password(self.password, self.again)
        with self.context.session_factory() as session:
            users.change_password(session, self.context.user, self.user_id, password)


class AccessDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        user: User,
        screens: Sequence[Screen],
        parent: QWidget,
    ) -> None:
        super().__init__(f"Screens for {user.username}", self._save_access, parent)
        self.context = context
        self.user_id = user.id
        self.access = {row.screen_code: row.is_allowed for row in user.access}
        self.screens = ScreenBoxes(
            screens, [code for code, on in self.access.items() if on]
        )
        self.form.addRow("Screens", self.screens)

    def _save_access(self) -> None:
        # Keep access to screens this window does not list.
        chosen = {**self.access, **self.screens.values()}
        with self.context.session_factory() as session:
            users.set_screen_access(session, self.context.user, self.user_id, chosen)


class UsersScreen(TableScreen):
    def __init__(
        self, context: AppContext, screens: Sequence[Screen] = SCREENS
    ) -> None:
        super().__init__("Users", ["Username", "Administrator", "Active", "Locked"])
        self.context = context
        self.screens = screens
        self.users: dict[int, User] = {}
        self.add_button("Add user", self.add_user)
        self.add_button("Set password", self.set_password, needs_row=True)
        self.add_button("Switch on / off", self.switch, needs_row=True)
        self.add_button("Unlock", self.unlock, needs_row=True)
        self.add_button("Administrator on / off", self.toggle_admin, needs_row=True)
        self.add_button("Screen access", self.set_access, needs_row=True)
        self.reload()

    def reload(self) -> None:
        with self.context.session_factory() as session:
            found = users.list_users(session, self.context.user)
        self.users = {user.id: user for user in found}
        self.set_rows(
            (
                user.id,
                [
                    user.username,
                    _yes(user.is_administrator),
                    _yes(user.is_active),
                    _yes(user.is_locked),
                ],
            )
            for user in found
        )

    def selected_user(self) -> User | None:
        return self.users.get(self.selected_id())

    def add_user(self) -> None:
        if NewUserDialog(self.context, self.screens, self).exec():
            self.reload()

    def set_password(self) -> None:
        user = self.selected_user()
        if user and PasswordDialog(self.context, user, self).exec():
            messages.show_info(self, f"The password for {user.username} was changed.")

    def set_access(self) -> None:
        user = self.selected_user()
        if user and AccessDialog(self.context, user, self.screens, self).exec():
            self.reload()

    def switch(self) -> None:
        user = self.selected_user()
        if user is None:
            return
        word = "off" if user.is_active else "on"
        if messages.confirm(self, f"Switch {word} the user {user.username}?"):
            self._change(users.set_active, user.id, not user.is_active)

    def toggle_admin(self) -> None:
        user = self.selected_user()
        if user is None:
            return
        question = (
            f"Remove administrator rights from {user.username}?"
            if user.is_administrator
            else f"Make {user.username} an administrator?"
        )
        if messages.confirm(self, question):
            self._change(users.set_administrator, user.id, not user.is_administrator)

    def unlock(self) -> None:
        user = self.selected_user()
        if user:
            self._change(users.unlock, user.id)

    def _change(self, service, *args) -> None:
        def run() -> None:
            with self.context.session_factory() as session:
                service(session, self.context.user, *args)

        messages.run_action(self, run)
        messages.run_action(self, self.reload)
