"""The list screen every master uses: search, add, edit, delete and print."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QLineEdit
from sqlalchemy.orm import Session

from pharmacy.services.settings import get_text
from pharmacy.ui.common import messages, printing
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen


@dataclass(frozen=True)
class Row:
    id: int
    cells: Sequence[str]
    record: Any
    group: str = ""  # heading on the printed list; rows of a group stay together


class MasterScreen(TableScreen):
    """Subclasses give ``title``, ``columns``, ``load``, ``dialog`` and ``remove``."""

    title = ""
    columns: Sequence[str] = ()

    def __init__(self, context: AppContext) -> None:
        super().__init__(self.title, self.columns)
        self.context = context
        self.rows: dict[int, Row] = {}

        self.search = QLineEdit()
        self.search.setPlaceholderText("Code or name")
        self.filters.addWidget(QLabel("Search"))
        self.filters.addWidget(self.search)
        # Wait for a pause in typing, so long lists are not read on every letter.
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(250)
        self._typing.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _text: self._typing.start())

        self.add_button("Add", self.add)
        self.add_button("Edit", self.edit, needs_row=True)
        self.add_button("Delete", self.delete, needs_row=True)
        self.add_button("Print", self.print_list)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self.edit())

    # Given by each screen.
    def load(self, session: Session, text: str) -> list[Row]:
        raise NotImplementedError

    def dialog(self, record: Any | None) -> FormDialog:
        raise NotImplementedError

    def remove(self, session: Session, record_id: int) -> None:
        raise NotImplementedError

    def reload(self) -> None:
        with self.context.session_factory() as session:
            found = self.load(session, self.search.text())
        self.rows = {row.id: row for row in found}
        self.set_rows((row.id, row.cells) for row in found)

    def refresh(self) -> None:
        messages.run_action(self, self.reload)

    def selected_row(self) -> Row | None:
        return self.rows.get(self.selected_id())

    def add(self) -> None:
        self._open(None)

    def edit(self) -> None:
        row = self.selected_row()
        if row:
            self._open(row.record)

    def delete(self) -> None:
        row = self.selected_row()
        if row is None:
            return
        name = " ".join(row.cells[:2])
        if not messages.confirm(self, f"Delete {name}? This cannot be undone."):
            return

        def run() -> None:
            with self.context.session_factory() as session:
                self.remove(session, row.id)

        messages.run_action(self, run)
        self.refresh()

    def printed_html(self) -> str:
        """The list as it is shown, including any search."""
        with self.context.session_factory() as session:
            shop = get_text(session, "shop_name")
        rows = sorted(self.rows.values(), key=lambda row: row.group)
        groups = [
            (heading, [row.cells[: self.printed_columns()] for row in members])
            for heading, members in groupby(rows, key=lambda row: row.group)
        ]
        heading = self.title
        if self.search.text().strip():
            heading += f" (search: {self.search.text().strip()})"
        return printing.list_html(
            shop, heading, self.columns[: self.printed_columns()], groups
        )

    def printed_columns(self) -> int:
        return len(self.columns)

    def print_list(self) -> None:
        def show() -> None:
            self.reload()
            printing.preview(self, self.printed_html())

        messages.run_action(self, show)

    def _open(self, record: Any | None) -> None:
        opened: list[FormDialog] = []
        built = messages.run_action(self, lambda: opened.append(self.dialog(record)))
        if built and opened[0].exec():
            self.refresh()
