"""Batch screen: edit, lock and split a product's batches (FR-PUR-09, FR-PUR-10)."""

import datetime as dt
from decimal import Decimal, InvalidOperation

from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QSpinBox, QWidget

from pharmacy.common.dates import format_expiry, parse_expiry
from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.stock import Batch
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.stock import batches
from pharmacy.ui.common import messages
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.product_picker import ProductPicker
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen

# (attribute, label)
PRICES = (
    ("mrp", "MRP"),
    ("purchase_rate", "Purchase rate"),
    ("sales_rate", "Sale rate"),
    ("ptr", "PTR"),
)


def _price(field: QLineEdit, label: str) -> Decimal:
    try:
        return Decimal(field.text().strip())
    except InvalidOperation:
        raise InvalidInput(f"Enter the {label} as a number.") from None


class BatchDialog(FormDialog):
    def __init__(self, context: AppContext, batch: Batch, parent: QWidget) -> None:
        super().__init__("Edit batch", self._store, parent)
        self.context = context
        self.batch_id = batch.id
        self.batch_no = QLineEdit(batch.batch_no)
        self.batch_no.setMaxLength(batches.BATCH_NO_LENGTH)
        self.expiry = QLineEdit(format_expiry(batch.expiry_date))
        self.expiry.setPlaceholderText("MM-YY")
        self.form.addRow("Batch number", self.batch_no)
        self.form.addRow("Expiry", self.expiry)
        self.prices: dict[str, QLineEdit] = {}
        for name, label in PRICES:
            self.prices[name] = QLineEdit(str(getattr(batch, name)))
            self.form.addRow(label, self.prices[name])

    def _store(self) -> None:
        typed = self.expiry.text().strip()
        prices = ProductPrices(
            **{name: _price(self.prices[name], label) for name, label in PRICES}
        )
        with self.context.session_factory() as session:
            batches.edit_batch(
                session,
                self.context.user,
                self.batch_id,
                self.batch_no.text(),
                parse_expiry(typed) if typed else None,
                prices,
            )


class LockDialog(FormDialog):
    def __init__(self, context: AppContext, batch: Batch, parent: QWidget) -> None:
        super().__init__(f"Lock batch {batch.batch_no}", self._store, parent)
        self.context = context
        self.batch_id = batch.id
        self.reason = QLineEdit()
        self.reason.setMaxLength(batches.LOCK_REASON_LENGTH)
        self.form.addRow("Reason", self.reason)

    def _store(self) -> None:
        with self.context.session_factory() as session:
            batches.lock_batch(
                session, self.context.user, self.batch_id, self.reason.text()
            )


class SplitDialog(FormDialog):
    def __init__(self, context: AppContext, batch: Batch, parent: QWidget) -> None:
        super().__init__(f"Split batch {batch.batch_no}", self._store, parent)
        self.context = context
        self.batch_id = batch.id
        self.quantity = QSpinBox()
        self.quantity.setRange(1, 9_999_999)
        self.new_batch_no = QLineEdit(batch.batch_no)
        self.new_batch_no.setMaxLength(batches.BATCH_NO_LENGTH)
        self.form.addRow("In stock", QLabel(str(batch.stock)))
        self.form.addRow("Quantity to move", self.quantity)
        self.form.addRow("New batch number", self.new_batch_no)

    def _store(self) -> None:
        with self.context.session_factory() as session:
            batches.split_batch(
                session,
                self.context.user,
                self.batch_id,
                self.quantity.value(),
                self.new_batch_no.text(),
                dt.date.today(),
            )


class BatchesScreen(TableScreen):
    def __init__(self, context: AppContext) -> None:
        super().__init__(
            "Batches",
            (
                "Batch",
                "Expiry",
                "Entered",
                "Stock",
                "MRP",
                "Purchase",
                "Sale",
                "PTR",
                "Locked",
            ),
        )
        self.context = context
        self.batches: dict[int, Batch] = {}
        self.picker = ProductPicker(context)
        self.picker.chosen.connect(self.refresh)
        self.in_stock = QCheckBox("Only batches with stock")
        self.in_stock.setChecked(True)
        self.in_stock.toggled.connect(lambda _on: self.refresh())
        self.filters.addWidget(self.picker, 1)
        self.filters.addWidget(self.in_stock)

        self.add_button("Edit", lambda: self._open(BatchDialog), needs_row=True)
        self.add_button("Split", lambda: self._open(SplitDialog), needs_row=True)
        self.add_button("Lock", lambda: self._open(LockDialog), needs_row=True)
        self.add_button("Unlock", self.unlock, needs_row=True)

    def reload(self) -> None:
        found = []
        if self.picker.product_id is not None:
            with self.context.session_factory() as session:
                found = batches.batches_for_product(
                    session,
                    self.picker.product_id,
                    in_stock_only=self.in_stock.isChecked(),
                )
        self.batches = {batch.id: batch for batch in found}
        self.set_rows(
            (
                b.id,
                (
                    b.batch_no,
                    format_expiry(b.expiry_date),
                    f"{b.entry_date:%d-%m-%Y}",
                    str(b.stock),
                    str(b.mrp),
                    str(b.purchase_rate),
                    str(b.sales_rate),
                    str(b.ptr),
                    b.lock_reason if b.is_locked else "",
                ),
            )
            for b in found
        )

    def refresh(self) -> None:
        messages.run_action(self, self.reload)

    def selected_batch(self) -> Batch | None:
        return self.batches.get(self.selected_id())

    def unlock(self) -> None:
        batch = self.selected_batch()
        if batch is None:
            return

        def run() -> None:
            with self.context.session_factory() as session:
                batches.unlock_batch(session, self.context.user, batch.id)

        messages.run_action(self, run)
        self.refresh()

    def _open(self, kind: type[FormDialog]) -> None:
        batch = self.selected_batch()
        if batch and kind(self.context, batch, self).exec():
            self.refresh()
