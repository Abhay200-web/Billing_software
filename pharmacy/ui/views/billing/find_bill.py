"""Find a bill: print, edit and cancel (FR-BIL-12 to FR-BIL-15)."""

import datetime as dt

from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QLineEdit, QVBoxLayout

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.billing import Bill
from pharmacy.services.billing import bills, printing, search
from pharmacy.services.security import auth
from pharmacy.ui.common import messages
from pharmacy.ui.common.screens import AppContext
from pharmacy.ui.common.table_screen import TableScreen
from pharmacy.ui.views.billing.bill_print import preview_bill
from pharmacy.ui.views.billing.new_bill import NewBillScreen

MOST_SHOWN = 500


def typed_date(text: str, label: str) -> dt.date | None:
    text = text.strip()
    if not text:
        return None
    try:
        return dt.datetime.strptime(text, "%d-%m-%Y").date()
    except ValueError:
        raise InvalidInput(f"Enter the {label} date as DD-MM-YYYY.") from None


class EditBillDialog(QDialog):
    def __init__(self, context: AppContext, bill_id: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit bill")
        self.resize(1150, 700)
        layout = QVBoxLayout(self)
        self.editor = NewBillScreen(context, bill_id=bill_id)
        self.editor.saved.connect(self.accept)
        layout.addWidget(self.editor)

    def reject(self) -> None:
        if messages.confirm(self, "Close without saving the changes to this bill?"):
            super().reject()


class FindBillScreen(TableScreen):
    def __init__(self, context: AppContext) -> None:
        super().__init__(
            "Find a bill",
            ("Date", "Bill no", "Type", "Customer", "Net", "Paid", "Status"),
        )
        self.context = context
        self.number = QLineEdit()
        self.customer = QLineEdit()
        self.date_from = QLineEdit()
        self.date_to = QLineEdit()
        for label, field in (
            ("Bill no", self.number),
            ("Customer", self.customer),
            ("From", self.date_from),
            ("To", self.date_to),
        ):
            self.filters.addWidget(QLabel(label))
            self.filters.addWidget(field)
            field.returnPressed.connect(self.refresh)
        for field in (self.date_from, self.date_to):
            field.setPlaceholderText("DD-MM-YYYY")
        self.unpaid = QCheckBox("Unpaid only")
        self.unpaid.toggled.connect(lambda _on: self.refresh())
        self.filters.addWidget(self.unpaid)

        with context.session_factory() as session:
            # Changing a bill needs the same access as making one.
            may_change = auth.can_open(session, context.user, bills.SCREEN_BILLING)
        self.add_button("Search", self.refresh)
        self.add_button("Print", self.print_bill, needs_row=True)
        self.add_button("Payments", self.payments, needs_row=True)
        if may_change:
            self.add_button("Edit", self.edit, needs_row=True)
            self.add_button("Cancel bill", self.cancel, needs_row=True)
        self.refresh()

    def reload(self) -> None:
        number = self.number.text().strip()
        if number and not (number.isascii() and number.isdecimal()):
            raise InvalidInput("Enter the bill number as a whole number.")
        with self.context.session_factory() as session:
            found: list[Bill] = search.search_bills(
                session,
                number=int(number) if number else None,
                customer_name=self.customer.text(),
                date_from=typed_date(self.date_from.text(), "from"),
                date_to=typed_date(self.date_to.text(), "to"),
            )
            if self.unpaid.isChecked():
                found = [b for b in found if not b.is_settled and not b.is_cancelled]
            rows = [
                (
                    b.id,
                    (
                        f"{b.bill_date:%d-%m-%Y}",
                        str(b.number),
                        "Cash" if b.is_cash else "Credit",
                        b.customer_name,
                        str(b.net),
                        str(b.amount_received),
                        "Cancelled"
                        if b.is_cancelled
                        else ("Paid" if b.is_settled else "Unpaid"),
                    ),
                )
                for b in found[:MOST_SHOWN]
            ]
        self.set_rows(rows)

    def refresh(self) -> None:
        messages.run_action(self, self.reload)

    def print_bill(self) -> None:
        bill_id = self.selected_id()
        if bill_id is None:
            return

        def run() -> None:
            with self.context.session_factory() as session:
                data = printing.bill_print_data(session, bill_id)
            preview_bill(self, data)

        messages.run_action(self, run)

    def payments(self) -> None:
        bill_id = self.selected_id()
        if bill_id is None:
            return

        def run() -> None:
            with self.context.session_factory() as session:
                paid = [
                    f"Receipt {r.number} of {r.receipt_date:%d-%m-%Y}: Rs {amount}"
                    for r, amount in search.bill_payments(session, bill_id)
                ]
            messages.show_info(self, "\n".join(paid) or "No receipt paid this bill.")

        messages.run_action(self, run)

    def edit(self) -> None:
        bill_id = self.selected_id()
        if bill_id is None:
            return
        opened: list[EditBillDialog] = []
        built = messages.run_action(
            self,
            lambda: opened.append(EditBillDialog(self.context, bill_id, self)),
        )
        if built and opened[0].editor.editing and opened[0].exec():
            self.refresh()

    def cancel(self) -> None:
        bill_id = self.selected_id()
        if bill_id is None or not messages.confirm(
            self, "Cancel this bill and put its stock back? This cannot be undone."
        ):
            return

        def run() -> None:
            with self.context.session_factory() as session:
                bills.cancel_bill(session, self.context.user, bill_id)

        messages.run_action(self, run)
        self.refresh()
