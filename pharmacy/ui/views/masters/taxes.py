"""Tax screen (FR-MST-06): one GST rate typed; the service splits it."""

from PySide6.QtWidgets import QLineEdit, QWidget
from sqlalchemy.orm import Session

from pharmacy.services.masters import taxes
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.master_screen import MasterScreen, Row
from pharmacy.ui.common.screens import AppContext


class TaxDialog(FormDialog):
    def __init__(self, context: AppContext, record, parent: QWidget) -> None:
        verb = "Add" if record is None else "Edit"
        super().__init__(f"{verb} tax code", self._store, parent)
        self.context = context
        self.record_id = None if record is None else record.id
        self.code = QLineEdit()
        self.code.setMaxLength(5)
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.rate = QLineEdit()
        self.form.addRow("Code", self.code)
        self.form.addRow("Name", self.name)
        self.form.addRow("GST rate %", self.rate)
        if record is not None:
            self.code.setText(record.code)
            self.code.setReadOnly(True)
            self.name.setText(record.name)
            self.rate.setText(str(record.igst_rate))

    def _store(self) -> None:
        with self.context.session_factory() as session:
            if self.record_id is None:
                taxes.create_tax(
                    session,
                    self.context.user,
                    self.code.text(),
                    self.name.text(),
                    self.rate.text(),
                )
            else:
                taxes.update_tax(
                    session,
                    self.context.user,
                    self.record_id,
                    self.name.text(),
                    self.rate.text(),
                )


class TaxesScreen(MasterScreen):
    title = "Tax codes"
    columns = ("Code", "Name", "CGST %", "SGST %", "IGST %")

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.reload()

    def load(self, session: Session, text: str) -> list[Row]:
        return [
            Row(
                tax.id,
                (
                    tax.code,
                    tax.name,
                    str(tax.cgst_rate),
                    str(tax.sgst_rate),
                    str(tax.igst_rate),
                ),
                tax,
            )
            for tax in taxes.search_taxes(session, text)
        ]

    def dialog(self, record) -> TaxDialog:
        return TaxDialog(self.context, record, self)

    def remove(self, session: Session, record_id: int) -> None:
        taxes.delete_tax(session, self.context.user, record_id)
