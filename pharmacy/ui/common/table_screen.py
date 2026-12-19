"""The shared layout: data table, action buttons at the bottom (NFR-USA-02)."""

from collections.abc import Callable, Iterable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class TableScreen(QWidget):
    def __init__(self, title: str, columns: Sequence[str]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        font = heading.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)

        self.filters = QHBoxLayout()
        layout.addLayout(self.filters)

        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(list(columns))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.table.itemSelectionChanged.connect(self._enable_buttons)
        layout.addWidget(self.table)

        self.buttons = QHBoxLayout()
        self.buttons.addStretch()
        layout.addLayout(self.buttons)
        self._needs_row: list[QPushButton] = []

    def add_button(
        self, text: str, action: Callable[[], None], *, needs_row: bool = False
    ) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda: action())
        self.buttons.addWidget(button)
        if needs_row:
            self._needs_row.append(button)
            button.setEnabled(False)
        return button

    def set_rows(self, rows: Iterable[tuple[int, Sequence[str]]]) -> None:
        """Show rows of (record id, cell texts), keeping the selected record."""
        selected = self.selected_id()
        rows = list(rows)
        self.table.clearSelection()
        self.table.setRowCount(len(rows))
        for row, (record_id, cells) in enumerate(rows):
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, record_id)
                self.table.setItem(row, column, item)
        for row, (record_id, _) in enumerate(rows):
            if record_id == selected:
                self.table.selectRow(row)
        self._enable_buttons()

    def selected_id(self) -> int | None:
        items = self.table.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else None

    def _enable_buttons(self) -> None:
        chosen = self.selected_id() is not None
        for button in self._needs_row:
            button.setEnabled(chosen)
