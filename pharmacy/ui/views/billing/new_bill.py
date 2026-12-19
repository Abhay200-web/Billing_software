"""The billing screen, made to be used from the keyboard (NFR-USA-01).

Enter moves on. F2 finds an item, F3 a customer, F4 shows the batches, F9 saves
and Esc clears the item being entered. All arithmetic, batch choice and warnings
come from the billing service.
"""

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QDate, QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pharmacy.common.errors import ConfirmationNeeded, InvalidInput, NotFound
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Customer, Product
from pharmacy.services.billing import bills, printing
from pharmacy.services.closing.daily import current_billing_date
from pharmacy.services.masters import customers, parties, products
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.views.billing.bill_print import preview_bill
from pharmacy.ui.views.billing.item_search import (
    ENTER_KEYS,
    CustomerSearchDialog,
    ItemSearchDialog,
    chosen_id,
    fill_table,
    make_table,
)

# A working total needs some name; it is never saved.
PREVIEW_NAME = "PREVIEW"


@dataclass(frozen=True)
class _Preview:
    data: printing.BillPrintData
    items_of_lines: tuple[int, ...]  # for each bill line, which entered item


def _whole(text: str, label: str) -> int:
    text = text.strip()
    if not text:
        return 0
    if not (text.isascii() and text.isdecimal()):
        raise InvalidInput(f"Enter the {label} as a whole number.")
    return int(text)


def _decimal(text: str, label: str) -> Decimal | None:
    text = text.strip()
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise InvalidInput(f"Enter the {label} as a number.") from None
    if not number.is_finite():
        raise InvalidInput(f"Enter the {label} as a number.")
    return number


def _date_edit(day: dt.date) -> QDateEdit:
    edit = QDateEdit(QDate(day.year, day.month, day.day))
    edit.setDisplayFormat("dd-MM-yyyy")
    edit.setCalendarPopup(True)
    return edit


def _items_of_lines(
    items: list[bills.SaleItem], lines: list[tuple[int, int]]
) -> tuple[int, ...]:
    """The service makes the lines in item order, and each item's lines add up to
    its quantity plus free quantity."""
    owners = []
    index, taken = 0, 0
    for quantity, free in lines:
        owners.append(index)
        taken += quantity + free
        if taken >= items[index].quantity + items[index].free_quantity:
            index, taken = index + 1, 0
    return tuple(owners)


class NewBillScreen(QWidget):
    """A new bill, or with ``bill_id`` the changes to a saved one."""

    saved = Signal()

    def __init__(self, context: AppContext, bill_id: int | None = None) -> None:
        super().__init__()
        self.context = context
        self.bill_id = bill_id
        self.editing = False  # set once the saved bill is on the screen
        self.items: list[bills.SaleItem] = []
        self.preview: _Preview | None = None
        self.customer_id: int | None = None
        self.product_id: int | None = None
        self.batch_id: int | None = None
        self._enter_moves: list[QWidget] = []

        layout = QVBoxLayout(self)
        heading = QLabel("New bill" if bill_id is None else "Edit bill")
        self.heading = heading
        font = heading.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        self._build_header(layout)
        self._build_entry(layout)

        self.table = make_table(
            (
                "Product",
                "Batch",
                "Expiry",
                "Qty",
                "Free",
                "MRP",
                "Rate",
                "GST %",
                "Discount",
                "Amount",
            )
        )
        layout.addWidget(self.table, 1)
        self._build_footer(layout)

        for keys, action in (
            ("F2", self.find_item),
            ("F3", self.find_customer),
            ("F4", self.find_batch),
            ("F9", self.save),
            ("F12", self.save_and_print),
            ("Esc", self.clear_entry),
        ):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        messages.run_action(self, self.new_bill)
        if bill_id is not None:
            messages.run_action(self, lambda: self._load(bill_id))

    def unsaved(self) -> bool:
        return bool(self.items)

    def _load(self, bill_id: int) -> None:
        """Put a saved bill on the screen, one item for each of its lines."""
        with self.context.session_factory() as session:
            bill = session.get(Bill, bill_id)
            if bill is None:
                raise NotFound("The bill was not found.")
            items = [
                bills.SaleItem(
                    product_id=line.product_id,
                    quantity=line.quantity,
                    free_quantity=line.free_quantity,
                    rate=line.rate,
                    item_discount_percent=line.item_discount_percent,
                    discount_percent=line.discount_percent,
                    batch_id=line.batch_id,
                )
                for line in bill.lines
            ]
            self.heading.setText(f"Edit bill {bill.number}")
            day = bill.bill_date
            self.date.setDate(QDate(day.year, day.month, day.day))
            self.kind.setCurrentIndex(0 if bill.is_cash else 1)
            self.customer_id = bill.customer_id
            self.customer.setText(bill.customer_name)
            self.salesman.setCurrentIndex(self.salesman.findData(bill.salesman_id))
            self.route.setCurrentIndex(self.route.findData(bill.route_id))
            self.supplied_by.setText(bill.supplied_by)
            if bill.delivery_date:
                self.delivery.setText(f"{bill.delivery_date:%d-%m-%Y}")
            if bill.bill_discount:
                self.bill_discount.setText(str(bill.bill_discount))
        self._show(items)
        self.editing = True

    def _build_header(self, layout: QVBoxLayout) -> None:
        with self.context.session_factory() as session:
            day = current_billing_date(session)
            salesmen = [(s.id, s.name) for s in parties.search_salesmen(session)]
            routes = [(r.id, r.name) for r in parties.search_routes(session)]
        self.date = _date_edit(day)
        self.kind = QComboBox()
        self.kind.addItem("Cash", True)
        self.kind.addItem("Credit", False)
        self.customer = QLineEdit()
        self.customer.setMaxLength(50)
        self.customer.setPlaceholderText("Name, or F3 to find a customer")
        self.customer.textEdited.connect(self._customer_typed)
        self.note = QLabel()
        self.salesman = QComboBox()
        self.route = QComboBox()
        for combo, found in ((self.salesman, salesmen), (self.route, routes)):
            combo.addItem("(the customer's)", None)
            for record_id, name in found:
                combo.addItem(name, record_id)
        self.supplied_by = QLineEdit()
        self.supplied_by.setMaxLength(50)
        self.delivery = QLineEdit()
        self.delivery.setPlaceholderText("DD-MM-YYYY")

        grid = QGridLayout()
        fields = (
            ("Date", self.date),
            ("Type", self.kind),
            ("Customer", self.customer),
            ("Salesman", self.salesman),
            ("Route", self.route),
            ("Supplied by", self.supplied_by),
            ("Delivery date", self.delivery),
        )
        for index, (label, widget) in enumerate(fields):
            row, column = divmod(index, 4)
            grid.addWidget(QLabel(label), row, column * 2)
            grid.addWidget(widget, row, column * 2 + 1)
            if widget is not self.customer:
                self._enter_next(widget)
        grid.addWidget(self.note, 1, 6, 1, 2)
        # The usual bill needs nothing between the customer and the items.
        self.customer.returnPressed.connect(lambda: self.product.setFocus())
        layout.addLayout(grid)

    def _build_entry(self, layout: QVBoxLayout) -> None:
        self.product = QLineEdit()
        self.product.setPlaceholderText("Item code or name, then Enter")
        self.product.returnPressed.connect(self.enter_product)
        self.product.textEdited.connect(self._product_typed)
        self.quantity = QLineEdit()
        self.free = QLineEdit()
        self.rate = QLineEdit()
        self.rate.setPlaceholderText("Batch rate")
        self.item_discount = QLineEdit()
        self.discount = QLineEdit()
        row = QHBoxLayout()
        for label, widget, stretch in (
            ("Item", self.product, 4),
            ("Qty", self.quantity, 1),
            ("Free", self.free, 1),
            ("Rate", self.rate, 1),
            ("Item disc %", self.item_discount, 1),
            ("Disc %", self.discount, 1),
        ):
            row.addWidget(QLabel(label))
            row.addWidget(widget, stretch)
        for widget in (self.quantity, self.free, self.rate, self.item_discount):
            self._enter_next(widget)
        # Enter on the last box adds the item.
        self.discount.returnPressed.connect(self.add_item)
        add = QPushButton("Add")
        add.clicked.connect(lambda: self.add_item())
        row.addWidget(add)
        layout.addLayout(row)

    def _build_footer(self, layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.addWidget(QLabel("Bill discount Rs"))
        self.bill_discount = QLineEdit()
        self.bill_discount.setFixedWidth(100)
        self.bill_discount.editingFinished.connect(self.recalculate)
        row.addWidget(self.bill_discount)
        row.addStretch()
        self.totals = QLabel()
        font = self.totals.font()
        font.setPointSize(font.pointSize() + 3)
        font.setBold(True)
        self.totals.setFont(font)
        row.addWidget(self.totals)
        layout.addLayout(row)

        buttons = QHBoxLayout()
        buttons.addStretch()
        actions = [("Remove item", self.remove_item)]
        if self.bill_id is None:
            actions.append(("Clear bill", self.clear_bill))
            actions.append(("Training bill", self.training_bill))
        actions.append(("Save and print (F12)", self.save_and_print))
        actions.append(("Save (F9)", self.save))
        for text, action in actions:
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, run=action: run())
            buttons.addWidget(button)
        layout.addLayout(buttons)

    # Keyboard

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        # After the menu has finished with the click that opened this screen.
        QTimer.singleShot(0, self.customer.setFocus)

    def _enter_next(self, widget: QWidget) -> None:
        widget.installEventFilter(self)
        self._enter_moves.append(widget)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            watched in self._enter_moves
            and event.type() == QEvent.Type.KeyPress
            and event.key() in ENTER_KEYS
        ):
            self.focusNextChild()
            return True
        return super().eventFilter(watched, event)

    # Customer

    def find_customer(self) -> None:
        def run() -> None:
            dialog = CustomerSearchDialog(self.context, self.customer.text(), self)
            if dialog.exec():
                self.choose_customer(dialog.customer_id)
                self.product.setFocus()

        messages.run_action(self, run)

    def choose_customer(self, customer_id: int) -> None:
        with self.context.session_factory() as session:
            found = session.get(Customer, customer_id)
            if found is None:
                raise NotFound("The customer was not found.")
            name, place = found.name, found.place
            warnings = customers.customer_warnings(found)
        self.customer_id = customer_id
        self.customer.setText(name)
        self.note.setText("  ".join(part for part in (place, *warnings) if part))

    def _customer_typed(self, _text: str) -> None:
        # A changed name is no longer the chosen record.
        self.customer_id = None
        self.note.clear()

    # Items

    def enter_product(self) -> None:
        """An exact code is taken at once; anything else opens the search."""
        if self.product_id is None:
            code = self.product.text().strip()
            try:
                with self.context.session_factory() as session:
                    self.product_id = products.product_for_code(session, code).id
            except NotFound:
                self.find_item()
                return
            messages.run_action(self, self._show_product)
        self.quantity.setFocus()

    def find_item(self) -> None:
        def run() -> None:
            text = "" if self.product_id else self.product.text()
            dialog = ItemSearchDialog(self.context, text, self)
            if dialog.exec():
                self.choose_item(dialog.product_id, dialog.batch_id)

        messages.run_action(self, run)

    def find_batch(self) -> None:
        """The batches of the item being entered, to pick one by hand."""

        def run() -> None:
            if self.product_id is None:
                raise InvalidInput("Choose the item first (F2).")
            code = self.product.text().split()[0]
            dialog = ItemSearchDialog(self.context, code, self)
            dialog.batches.setFocus()
            if dialog.exec():
                self.choose_item(dialog.product_id, dialog.batch_id)

        messages.run_action(self, run)

    def choose_item(self, product_id: int, batch_id: int | None = None) -> None:
        self.product_id, self.batch_id = product_id, batch_id
        self._show_product()
        self.quantity.setFocus()

    def _show_product(self) -> None:
        with self.context.session_factory() as session:
            found = session.get(Product, self.product_id)
            self.product.setText(f"{found.code}  {found.name}")

    def _product_typed(self, _text: str) -> None:
        self.product_id = self.batch_id = None

    def add_item(self) -> None:
        def run() -> None:
            if self.product_id is None:
                raise InvalidInput("Choose the item first (F2).")
            item = bills.SaleItem(
                product_id=self.product_id,
                quantity=_whole(self.quantity.text(), "quantity"),
                free_quantity=_whole(self.free.text(), "free quantity"),
                rate=_decimal(self.rate.text(), "rate"),
                item_discount_percent=_decimal(
                    self.item_discount.text(), "item discount"
                )
                or Decimal(0),
                discount_percent=_decimal(self.discount.text(), "discount")
                or Decimal(0),
                batch_id=self.batch_id,
            )
            # Worked out before it is kept: too little stock refuses the item.
            self._show([*self.items, item])
            self.clear_entry()

        messages.run_action(self, run)

    def remove_item(self) -> None:
        line = self.table.currentRow()
        if self.preview is None or chosen_id(self.table) is None:
            return
        index = self.preview.items_of_lines[line]
        items = self.items[:index] + self.items[index + 1 :]
        messages.run_action(self, lambda: self._show(items))

    def clear_entry(self) -> None:
        self.product_id = self.batch_id = None
        for field in (
            self.product,
            self.quantity,
            self.free,
            self.rate,
            self.item_discount,
            self.discount,
        ):
            field.clear()
        self.product.setFocus()

    # The bill

    def request(self, items: list[bills.SaleItem]) -> bills.BillRequest:
        typed = self.delivery.text().strip()
        delivery = None
        if typed:
            try:
                delivery = dt.datetime.strptime(typed, "%d-%m-%Y").date()
            except ValueError:
                raise InvalidInput(
                    "Enter the delivery date as DD-MM-YYYY, for example 05-01-2027."
                ) from None
        return bills.BillRequest(
            bill_date=self.date.date().toPython(),
            is_cash=self.kind.currentData(),
            items=tuple(items),
            customer_id=self.customer_id,
            customer_name=self.customer.text(),
            bill_discount=_decimal(self.bill_discount.text(), "bill discount")
            or Decimal("0.00"),
            salesman_id=self.salesman.currentData(),
            route_id=self.route.currentData(),
            supplied_by=self.supplied_by.text(),
            delivery_date=delivery,
        )

    def _show(self, items: list[bills.SaleItem]) -> None:
        """Work the items out and show them; nothing changes if that fails."""
        preview = None
        if items:
            request = self.request(items)
            if request.customer_id is None:
                # The totals do not depend on who is buying.
                request = replace(
                    request,
                    is_cash=True,
                    customer_name=request.customer_name.strip() or PREVIEW_NAME,
                )
            with self.context.session_factory() as session:
                if self.bill_id is None:
                    bill = bills.dummy_bill(session, request)
                else:
                    bill = bills.preview_edit(session, self.bill_id, request)
                owners = _items_of_lines(
                    items, [(ln.quantity, ln.free_quantity) for ln in bill.lines]
                )
                preview = _Preview(printing.dummy_print_data(session, bill), owners)
        self.items, self.preview = items, preview
        lines = () if preview is None else preview.data.lines
        fill_table(
            self.table,
            [
                (
                    number,
                    (
                        line.product_name,
                        line.batch_no,
                        f"{line.expiry_date:%m-%y}" if line.expiry_date else "",
                        str(line.quantity),
                        str(line.free_quantity),
                        str(line.mrp),
                        str(line.rate),
                        str(line.gst_percent),
                        str(line.discount),
                        str(line.total),
                    ),
                )
                for number, line in enumerate(lines)
            ],
        )
        if preview is None:
            self.totals.setText("Net Rs 0.00")
            return
        data = preview.data
        self.totals.setText(
            f"Taxable {data.taxable}   CGST {data.cgst}   SGST {data.sgst}   "
            f"Discount {data.cash_discount}   Rounding {data.rounding}   "
            f"Net Rs {data.net}"
        )

    def recalculate(self) -> None:
        if self.items:
            messages.run_action(self, lambda: self._show(self.items))

    def training_bill(self) -> None:
        def run() -> None:
            request = self.request(self.items)
            with self.context.session_factory() as session:
                bill = bills.dummy_bill(session, request)
                data = printing.dummy_print_data(session, bill)
            preview_bill(self, data)

        messages.run_action(self, run)

    def save(self) -> None:
        messages.run_action(self, self._save)

    def save_and_print(self) -> None:
        messages.run_action(self, lambda: self._save(print_it=True))

    def _save(self, *, print_it: bool = False) -> None:
        request = self.request(self.items)
        try:
            bill_id, number, net = self._store(request, confirmed=False)
        except ConfirmationNeeded as needed:
            question = "\n".join(needed.warnings) + "\n\nSave the bill anyway?"
            if not messages.confirm(self, question):
                return
            bill_id, number, net = self._store(request, confirmed=True)
        self.items = []
        if self.bill_id is None:
            self.new_bill()
        messages.show_info(self, f"Bill {number} saved. Net Rs {net}.")
        if print_it:
            with self.context.session_factory() as session:
                data = printing.bill_print_data(session, bill_id)
            preview_bill(self, data)
        self.saved.emit()

    def _store(
        self, request: bills.BillRequest, *, confirmed: bool
    ) -> tuple[int, int, Decimal]:
        with self.context.session_factory() as session:
            if self.bill_id is None:
                bill = bills.save_bill(
                    session, self.context.user, request, confirmed=confirmed
                )
            else:
                bill = bills.edit_bill(
                    session,
                    self.context.user,
                    self.bill_id,
                    request,
                    confirmed=confirmed,
                )
            return bill.id, bill.number, bill.net

    def clear_bill(self) -> None:
        if self.items and not messages.confirm(
            self, "Clear this bill? It has not been saved."
        ):
            return
        messages.run_action(self, self.new_bill)

    def new_bill(self) -> None:
        """Empty the form. The date stays, for the next bill."""
        self.customer_id = None
        for field in (
            self.customer,
            self.supplied_by,
            self.delivery,
            self.bill_discount,
        ):
            field.clear()
        self.note.clear()
        for combo in (self.kind, self.salesman, self.route):
            combo.setCurrentIndex(0)
        self._show([])
        self.clear_entry()
        self.customer.setFocus()
