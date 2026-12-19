"""Stock verification screen: count the shelf, correct the stock (FR-STK-03)."""

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QLabel,
    QTableWidgetItem,
)

from pharmacy.common.dates import format_expiry
from pharmacy.common.errors import InvalidInput
from pharmacy.services.stock import verification
from pharmacy.ui.common import messages
from pharmacy.ui.common.product_picker import company_combo
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen

COUNTED = 5  # the only column that is typed into
MOST_MISMATCHES = 15


class VerificationScreen(TableScreen):
    def __init__(self, context: AppContext) -> None:
        super().__init__(
            "Stock verification",
            ("Code", "Product", "Batch", "Expiry", "Stock", "Counted"),
        )
        self.context = context
        self.lines: list[verification.CountLine] = []
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)

        self.company = company_combo(context)
        self.empty = QCheckBox("Include batches with no stock")
        self.filters.addWidget(QLabel("Company"))
        self.filters.addWidget(self.company, 1)
        self.filters.addWidget(self.empty)

        self.add_button("Open count list", self.open_list)
        self.add_button("Save count", self.save)
        self.add_button("Check stock records", self.check)

    def open_list(self) -> None:
        typed = any(self._typed(row) for row in range(len(self.lines)))
        question = "The quantities you typed are not saved. Open the list again?"
        if typed and not messages.confirm(self, question):
            return
        messages.run_action(self, self.reload)

    def reload(self) -> None:
        if self.company.currentData() is None:
            raise InvalidInput("Add a company first.")
        with self.context.session_factory() as session:
            self.lines = verification.count_lines(
                session,
                self.company.currentData(),
                include_empty=self.empty.isChecked(),
            )
        self.table.setRowCount(0)
        self.set_rows(
            (
                line.batch_id,
                (
                    line.product_code,
                    line.product_name,
                    line.batch_no,
                    format_expiry(line.expiry_date),
                    str(line.stock),
                    "",
                ),
            )
            for line in self.lines
        )
        for row in range(self.table.rowCount()):
            for column in range(COUNTED):
                item = self.table.item(row, column)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

    def counts(self) -> list[verification.BatchCount]:
        """The rows with a typed quantity; an empty box is not counted."""
        counts = []
        for row, line in enumerate(self.lines):
            text = self._typed(row)
            if not text:
                continue
            if not (text.isascii() and text.isdecimal()):
                raise InvalidInput(
                    f"Enter a whole number for batch {line.batch_no} of "
                    f"{line.product_name}."
                )
            counts.append(verification.BatchCount(line.batch_id, line.stock, int(text)))
        return counts

    def save(self) -> None:
        messages.run_action(self, self._save)

    def check(self) -> None:
        def run() -> None:
            with self.context.session_factory() as session:
                found = verification.check_stock(session)
            if not found:
                messages.show_info(self, "The stock records are correct.")
                return
            lines = [
                f"{m.product_code} {m.batch_no or '(product total)'}: "
                f"saved {m.saved}, history {m.expected}"
                for m in found[:MOST_MISMATCHES]
            ]
            messages.show_info(
                self,
                f"{len(found)} stock records do not match their history:\n"
                + "\n".join(lines),
            )

        messages.run_action(self, run)

    def _typed(self, row: int) -> str:
        item: QTableWidgetItem | None = self.table.item(row, COUNTED)
        return "" if item is None else item.text().strip()

    def _save(self) -> None:
        # A box still being typed in is kept only when it loses the focus.
        self.table.setCurrentItem(None)
        counts = self.counts()
        if not counts:
            raise InvalidInput("Type the counted quantity of at least one batch.")
        changed = sum(count.counted != count.shown for count in counts)
        question = (
            f"{len(counts)} batches counted; the stock of {changed} will change. "
            "Save the count?"
        )
        if not messages.confirm(self, question):
            return
        with self.context.session_factory() as session:
            verification.count_stock(
                session, self.context.user, counts, dt.date.today()
            )
        messages.show_info(self, f"Saved. The stock of {changed} batches changed.")
        self.reload()
