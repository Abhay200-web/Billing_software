"""Category, content and store screens: a code and a name (FR-MST-04, 05, 07)."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtWidgets import QLineEdit, QWidget
from sqlalchemy.orm import Session

from pharmacy.services.masters import categories, contents, stores
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.master_screen import MasterScreen, Row
from pharmacy.ui.common.screens import AppContext


@dataclass(frozen=True)
class CodeNameService:
    """The service functions behind one code and name screen."""

    label: str
    search: Callable
    next_code: Callable
    create: Callable
    update: Callable
    delete: Callable


class CodeNameDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        service: CodeNameService,
        record,
        parent: QWidget,
    ) -> None:
        verb = "Add" if record is None else "Edit"
        super().__init__(f"{verb} {service.label}", self._store, parent)
        self.context = context
        self.service = service
        self.record_id = None if record is None else record.id
        self.code = QLineEdit()
        self.code.setMaxLength(5)
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.form.addRow("Code", self.code)
        self.form.addRow("Name", self.name)
        if record is None:
            with context.session_factory() as session:
                self.code.setText(service.next_code(session))
            self.name.setFocus()
        else:
            self.code.setText(record.code)
            self.code.setReadOnly(True)
            self.name.setText(record.name)

    def _store(self) -> None:
        with self.context.session_factory() as session:
            if self.record_id is None:
                self.service.create(
                    session, self.context.user, self.code.text(), self.name.text()
                )
            else:
                self.service.update(
                    session, self.context.user, self.record_id, self.name.text()
                )


class CodeNameScreen(MasterScreen):
    columns = ("Code", "Name")
    service: CodeNameService

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.reload()

    def load(self, session: Session, text: str) -> list[Row]:
        return [
            Row(record.id, (record.code, record.name), record)
            for record in self.service.search(session, text)
        ]

    def dialog(self, record) -> CodeNameDialog:
        return CodeNameDialog(self.context, self.service, record, self)

    def remove(self, session: Session, record_id: int) -> None:
        self.service.delete(session, self.context.user, record_id)


class CategoriesScreen(CodeNameScreen):
    title = "Categories"
    service = CodeNameService(
        "category",
        categories.search_categories,
        categories.next_category_code,
        categories.create_category,
        categories.update_category,
        categories.delete_category,
    )


class ContentsScreen(CodeNameScreen):
    title = "Contents"
    service = CodeNameService(
        "content",
        contents.search_contents,
        contents.next_content_code,
        contents.create_content,
        contents.update_content,
        contents.delete_content,
    )


class StoresScreen(CodeNameScreen):
    title = "Stores"
    service = CodeNameService(
        "store",
        stores.search_stores,
        stores.next_store_code,
        stores.create_store,
        stores.update_store,
        stores.delete_store,
    )
