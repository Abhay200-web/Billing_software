"""Find a product by part of its code or name, and pick a company."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from pharmacy.services.masters import companies, products
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import AppContext

MOST_SHOWN = 100  # more typing narrows the list


class ProductPicker(QWidget):
    """``product_id`` is the highlighted product; ``chosen`` reports a change."""

    chosen = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self.context = context
        # Keep its own height; the table below takes the spare room.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Product code or name")
        self.found = QListWidget()
        self.found.setMaximumHeight(120)
        layout.addWidget(self.search)
        layout.addWidget(self.found)

        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(250)
        self._typing.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _text: self._typing.start())
        self.search.returnPressed.connect(self.refresh)
        self.found.currentItemChanged.connect(lambda _new, _old: self.chosen.emit())

    @property
    def product_id(self) -> int | None:
        item = self.found.currentItem()
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    def refresh(self) -> None:
        self._typing.stop()
        messages.run_action(self, self._reload)

    def _reload(self) -> None:
        text = self.search.text().strip()
        items = []
        if text:
            with self.context.session_factory() as session:
                items = [
                    (p.id, f"{p.code}  {p.name}  {p.packing}".rstrip())
                    for p in products.search_products(session, text)[:MOST_SHOWN]
                ]
        self.found.clear()
        for product_id, label in items:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, product_id)
            self.found.addItem(item)
        if items:
            self.found.setCurrentRow(0)
        else:
            self.chosen.emit()


def company_combo(context: AppContext) -> QComboBox:
    """Every company, with its id as the item's data."""
    combo = QComboBox()
    with context.session_factory() as session:
        for company in companies.search_companies(session):
            combo.addItem(f"{company.code} {company.name}", company.id)
    return combo
