"""Search popups for billing: items with their batches, and customers (FR-BIL-01)."""

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pharmacy.common.dates import format_expiry
from pharmacy.services.billing import search
from pharmacy.services.masters import customers, suppliers
from pharmacy.ui.common import messages
from pharmacy.ui.common.product_picker import company_combo
from pharmacy.ui.common.screens import AppContext

MOST_SHOWN = 200  # more typing narrows the list
ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def make_table(columns: Sequence[str]) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(list(columns))
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def fill_table(table: QTableWidget, rows: Sequence[tuple[int, Sequence[str]]]) -> None:
    """Show rows of (record id, cell texts) and highlight the first."""
    table.setRowCount(0)
    table.setRowCount(len(rows))
    for row, (record_id, cells) in enumerate(rows):
        for column, text in enumerate(cells):
            item = QTableWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, record_id)
            table.setItem(row, column, item)
    if rows:
        table.selectRow(0)


def chosen_id(table: QTableWidget) -> int | None:
    item = table.item(table.currentRow(), 0)
    return None if item is None else item.data(Qt.ItemDataRole.UserRole)


class _SearchDialog(QDialog):
    """Type to narrow, arrows to move, Enter to choose, Esc to leave."""

    def __init__(self, title: str, text: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(820, 520)
        self.layout_ = QVBoxLayout(self)
        self.search = QLineEdit(text)
        self.search.setPlaceholderText("Code or name")
        self.search.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in ENTER_KEYS:
                self.choose()
                return True
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and watched is self.search:
                table = self.main_table
                step = 1 if key == Qt.Key.Key_Down else -1
                row = max(0, min(table.rowCount() - 1, table.currentRow() + step))
                table.selectRow(row)
                return True
        return super().eventFilter(watched, event)

    def refresh(self) -> None:
        messages.run_action(self, self.reload)


class ItemSearchDialog(_SearchDialog):
    """After ``exec``: ``product_id``, and ``batch_id`` if a batch was chosen."""

    def __init__(
        self, context: AppContext, text: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__("Find an item", text, parent)
        self.context = context
        self.product_id: int | None = None
        self.batch_id: int | None = None

        self.company = company_combo(context)
        self.company.insertItem(0, "All companies", None)
        self.company.setCurrentIndex(0)
        self.supplier = company_combo(context)
        self.supplier.clear()
        self.supplier.addItem("All suppliers", None)
        with context.session_factory() as session:
            for supplier in suppliers.search_suppliers(session):
                self.supplier.addItem(supplier.name, supplier.id)
        self.in_stock = QCheckBox("In stock only")
        self.in_stock.setChecked(True)

        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.company)
        filters.addWidget(self.supplier)
        filters.addWidget(self.in_stock)
        self.layout_.addLayout(filters)
        self.products = make_table(("Code", "Name", "Packing", "Stock", "MRP"))
        self.batches = make_table(
            ("Batch", "Expiry", "Stock", "MRP", "Sale rate", "Supplier")
        )
        self.main_table = self.products
        self.layout_.addWidget(self.products, 3)
        self.layout_.addWidget(self.batches, 2)

        self.search.textChanged.connect(lambda _text: self.refresh())
        self.company.currentIndexChanged.connect(lambda _index: self.refresh())
        self.supplier.currentIndexChanged.connect(lambda _index: self.refresh())
        self.in_stock.toggled.connect(lambda _on: self.refresh())
        self.products.itemSelectionChanged.connect(self._show_batches)
        self.products.cellDoubleClicked.connect(lambda _r, _c: self.choose())
        self.batches.cellDoubleClicked.connect(lambda _r, _c: self.choose(True))
        self.products.installEventFilter(self)
        self.batches.installEventFilter(self)
        self.refresh()

    def reload(self) -> None:
        with self.context.session_factory() as session:
            found = search.search_items(
                session,
                self.search.text(),
                company_id=self.company.currentData(),
                supplier_id=self.supplier.currentData(),
                in_stock_only=self.in_stock.isChecked(),
            )
            rows = [
                (p.id, (p.code, p.name, p.packing, str(p.stock), str(p.mrp)))
                for p in found[:MOST_SHOWN]
            ]
        fill_table(self.products, rows)
        self._show_batches()

    def choose(self, batch: bool | None = None) -> None:
        """Take the item; with the batch list in use, that batch too."""
        product_id = chosen_id(self.products)
        if product_id is None:
            return
        if batch is None:
            batch = self.batches.hasFocus()
        self.product_id = product_id
        self.batch_id = chosen_id(self.batches) if batch else None
        self.accept()

    def _show_batches(self) -> None:
        product_id = chosen_id(self.products)
        rows = []
        if product_id is not None:
            with self.context.session_factory() as session:
                rows = [
                    (
                        found.batch.id,
                        (
                            found.batch.batch_no,
                            format_expiry(found.batch.expiry_date),
                            str(found.batch.stock),
                            str(found.batch.mrp),
                            str(found.batch.sales_rate),
                            found.supplier_name,
                        ),
                    )
                    for found in search.item_batches(session, product_id)
                ]
        fill_table(self.batches, rows)


class CustomerSearchDialog(_SearchDialog):
    """After ``exec``: ``customer_id``."""

    def __init__(
        self, context: AppContext, text: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__("Find a customer", text, parent)
        self.context = context
        self.customer_id: int | None = None
        self.layout_.addWidget(self.search)
        self.customers = make_table(("Code", "Name", "Place", "Phone"))
        self.main_table = self.customers
        self.layout_.addWidget(self.customers)
        self.search.textChanged.connect(lambda _text: self.refresh())
        self.customers.cellDoubleClicked.connect(lambda _r, _c: self.choose())
        self.customers.installEventFilter(self)
        self.refresh()

    def reload(self) -> None:
        with self.context.session_factory() as session:
            rows = [
                (c.id, (c.code, c.name, c.place, c.phone))
                for c in customers.search_customers(session, self.search.text())[
                    :MOST_SHOWN
                ]
            ]
        fill_table(self.customers, rows)

    def choose(self) -> None:
        self.customer_id = chosen_id(self.customers)
        if self.customer_id is not None:
            self.accept()
