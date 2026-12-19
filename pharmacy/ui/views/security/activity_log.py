"""View and filter the activity log (FR-SEC-06). Administrators only."""

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QComboBox, QDateEdit, QLabel

from pharmacy.services.security import activity, users
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen

ALL = "All"


class ActivityLogScreen(TableScreen):
    def __init__(self, context: AppContext) -> None:
        super().__init__(
            "Activity log", ["Date and time", "User", "Screen", "Action", "Details"]
        )
        self.context = context
        today = QDate.currentDate()
        self.date_from = self._date("From", today.addDays(-7))
        self.date_to = self._date("To", today)
        self.user = self._combo("User")
        self.screen = self._combo("Screen")
        self.action = self._combo("Action")
        self.filters.addStretch()
        with context.session_factory() as session:
            for user in users.list_users(session, context.user):
                self.user.addItem(user.username, user.id)
        self.add_button("Show", lambda: messages.run_action(self, self.reload))
        self.reload()

    def reload(self) -> None:
        dates = {
            "date_from": self.date_from.date().toPython(),
            "date_to": self.date_to.date().toPython(),
        }
        with self.context.session_factory() as session:
            in_period = activity.list_activity(session, self.context.user, **dates)
            self._offer(self.screen, {entry.screen for entry in in_period})
            self._offer(self.action, {entry.action for entry in in_period})
            entries = activity.list_activity(
                session,
                self.context.user,
                user_id=self.user.currentData(),
                screen=self.screen.currentData(),
                action=self.action.currentData(),
                **dates,
            )
        self.set_rows(
            (
                entry.id,
                [
                    entry.created_at.strftime("%d-%m-%Y %H:%M"),
                    entry.username,
                    entry.screen,
                    entry.action,
                    entry.details,
                ],
            )
            for entry in entries
        )

    def _date(self, label: str, value: QDate) -> QDateEdit:
        field = QDateEdit(value)
        field.setCalendarPopup(True)
        field.setDisplayFormat("dd-MM-yyyy")
        self.filters.addWidget(QLabel(label))
        self.filters.addWidget(field)
        return field

    def _combo(self, label: str) -> QComboBox:
        combo = QComboBox()
        combo.addItem(ALL, None)
        combo.setMinimumWidth(130)
        self.filters.addWidget(QLabel(label))
        self.filters.addWidget(combo)
        return combo

    def _offer(self, combo: QComboBox, values: set[str]) -> None:
        chosen = combo.currentData()
        combo.clear()
        combo.addItem(ALL, None)
        for value in sorted(values | ({chosen} if chosen else set())):
            combo.addItem(value, value)
        combo.setCurrentIndex(max(combo.findData(chosen), 0))
