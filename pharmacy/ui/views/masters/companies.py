"""Company screen with each company's divisions (FR-MST-02, FR-MST-03)."""

from PySide6.QtWidgets import QDialog, QLineEdit, QSpinBox, QVBoxLayout, QWidget
from sqlalchemy.orm import Session

from pharmacy.services.masters import companies
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.master_screen import MasterScreen, Row
from pharmacy.ui.common.screens import AppContext

# (attribute, label, longest text the service accepts)
COMPANY_FIELDS = (
    ("name", "Name", 50),
    ("short_name", "Short name (on bills)", 7),
    ("place", "Place", 50),
    ("address", "Address", 150),
    ("phone", "Phone", 30),
    ("account_code", "Account code", 8),
    ("group_code", "Group", 2),
    ("ftp_folder", "FTP folder", 15),
)


def _field(length: int, text: str = "") -> QLineEdit:
    field = QLineEdit(text)
    field.setMaxLength(length)
    return field


class CompanyDialog(FormDialog):
    def __init__(self, context: AppContext, record, parent: QWidget) -> None:
        verb = "Add" if record is None else "Edit"
        super().__init__(f"{verb} company", self._store, parent)
        self.context = context
        self.record_id = None if record is None else record.id
        self.code = _field(3)
        self.form.addRow("Code", self.code)
        self.fields: dict[str, QLineEdit] = {}
        for name, label, length in COMPANY_FIELDS:
            value = "" if record is None else getattr(record, name)
            self.fields[name] = _field(length, value)
            self.form.addRow(label, self.fields[name])
        if record is None:
            with context.session_factory() as session:
                self.code.setText(companies.next_company_code(session))
            self.fields["name"].setFocus()
        else:
            self.code.setText(record.code)
            self.code.setReadOnly(True)

    def _store(self) -> None:
        details = companies.CompanyDetails(
            **{name: field.text() for name, field in self.fields.items()}
        )
        with self.context.session_factory() as session:
            if self.record_id is None:
                companies.create_company(
                    session, self.context.user, self.code.text(), details
                )
            else:
                companies.update_company(
                    session, self.context.user, self.record_id, details
                )


class DivisionDialog(FormDialog):
    def __init__(
        self, context: AppContext, company_id: int, record, parent: QWidget
    ) -> None:
        verb = "Add" if record is None else "Edit"
        super().__init__(f"{verb} division", self._store, parent)
        self.context = context
        self.company_id = company_id
        self.record_id = None if record is None else record.id
        self.number = QSpinBox()
        self.number.setRange(1, companies.HIGHEST_DIVISION_NUMBER)
        self.name = _field(40)
        self.ftp_folder = _field(15)
        self.form.addRow("Number", self.number)
        self.form.addRow("Name", self.name)
        self.form.addRow("FTP folder", self.ftp_folder)
        if record is not None:
            self.number.setValue(record.number)
            self.number.setEnabled(False)
            self.name.setText(record.name)
            self.ftp_folder.setText(record.ftp_folder)

    def _store(self) -> None:
        with self.context.session_factory() as session:
            if self.record_id is None:
                companies.add_division(
                    session,
                    self.context.user,
                    self.company_id,
                    self.number.value(),
                    self.name.text(),
                    self.ftp_folder.text(),
                )
            else:
                companies.update_division(
                    session,
                    self.context.user,
                    self.record_id,
                    self.name.text(),
                    self.ftp_folder.text(),
                )


class DivisionsScreen(MasterScreen):
    title = "Divisions"
    columns = ("Number", "Name", "FTP folder")

    def __init__(self, context: AppContext, company_id: int, company_name: str) -> None:
        self.title = f"Divisions of {company_name}"
        super().__init__(context)
        self.company_id = company_id
        self.search.setPlaceholderText("Name")
        self.reload()

    def load(self, session: Session, text: str) -> list[Row]:
        key = text.strip().upper()
        return [
            Row(d.id, (str(d.number), d.name, d.ftp_folder), d)
            for d in companies.list_divisions(session, self.company_id)
            if key in d.name.upper()
        ]

    def dialog(self, record) -> DivisionDialog:
        return DivisionDialog(self.context, self.company_id, record, self)

    def remove(self, session: Session, record_id: int) -> None:
        companies.delete_division(session, self.context.user, record_id)


class CompaniesScreen(MasterScreen):
    title = "Companies"
    columns = ("Code", "Name", "Short name", "Place", "Phone")

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.add_button("Divisions", self.divisions, needs_row=True)
        self.reload()

    def load(self, session: Session, text: str) -> list[Row]:
        return [
            Row(c.id, (c.code, c.name, c.short_name, c.place, c.phone), c)
            for c in companies.search_companies(session, text)
        ]

    def dialog(self, record) -> CompanyDialog:
        return CompanyDialog(self.context, record, self)

    def remove(self, session: Session, record_id: int) -> None:
        companies.delete_company(session, self.context.user, record_id)

    def divisions(self) -> None:
        row = self.selected_row()
        if row is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Divisions")
        dialog.resize(650, 450)
        layout = QVBoxLayout(dialog)
        layout.addWidget(DivisionsScreen(self.context, row.id, row.record.name))
        dialog.exec()
