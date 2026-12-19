"""Product transfer screen: move products to another company (FR-STK-04)."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from pharmacy.common.errors import InvalidInput
from pharmacy.services.stock import transfer
from pharmacy.ui.common import messages
from pharmacy.ui.common.product_picker import ProductPicker, company_combo
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen


class TransferScreen(TableScreen):
    """The table lists what has been moved since the screen was opened."""

    def __init__(self, context: AppContext) -> None:
        super().__init__("Product transfer", ("Old code", "New code", "Product"))
        self.context = context
        self.moved: list[tuple[str, str, str]] = []

        self.picker = ProductPicker(context)
        self.target = company_combo(context)
        self.filters.addWidget(self.picker, 1)
        self.filters.addWidget(QLabel("Move to"))
        self.filters.addWidget(self.target)
        move = QPushButton("Move product")
        move.clicked.connect(lambda: self.move_product())
        self.filters.addWidget(move)

        whole = QHBoxLayout()
        self.source = company_combo(context)
        self.whole_target = company_combo(context)
        whole.addWidget(QLabel("Or move every product of"))
        whole.addWidget(self.source, 1)
        whole.addWidget(QLabel("to"))
        whole.addWidget(self.whole_target, 1)
        move_all = QPushButton("Move all")
        move_all.clicked.connect(lambda: self.move_company())
        whole.addWidget(move_all)
        layout = self.layout()
        layout.insertLayout(layout.indexOf(self.table), whole)

    def move_product(self) -> None:
        messages.run_action(self, self._move_product)
        self.picker.refresh()  # the code has changed

    def move_company(self) -> None:
        messages.run_action(self, self._move_company)
        self.picker.refresh()

    def _move_product(self) -> None:
        item = self.picker.found.currentItem()
        if item is None:
            raise InvalidInput("Find the product to move first.")
        question = (
            f"Move {item.text()} to {self.target.currentText()}? It gets a new code."
        )
        if not messages.confirm(self, question):
            return
        with self.context.session_factory() as session:
            done = transfer.transfer_product(
                session,
                self.context.user,
                self.picker.product_id,
                self.target.currentData(),
            )
            self._show([done])

    def _move_company(self) -> None:
        if self.source.currentData() is None:
            raise InvalidInput("Add a company first.")
        question = (
            f"Move EVERY product of {self.source.currentText()} to "
            f"{self.whole_target.currentText()}? Each gets a new code."
        )
        if not messages.confirm(self, question):
            return
        with self.context.session_factory() as session:
            done = transfer.transfer_company_products(
                session,
                self.context.user,
                self.source.currentData(),
                self.whole_target.currentData(),
            )
            self._show(done)
        messages.show_info(self, f"{len(done)} products moved.")

    def _show(self, done: list) -> None:
        """Add the moves to the table. Call while their session is open."""
        self.moved += [(t.old_code, t.new_code, t.product.name) for t in done]
        self.set_rows(enumerate(self.moved))
