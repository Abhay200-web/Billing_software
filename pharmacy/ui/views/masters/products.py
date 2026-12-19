"""Product screen (FR-MST-01). Prices are shown; purchases set them."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLabel,
    QLineEdit,
    QSpinBox,
    QWidget,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.services.masters import categories, companies, contents, products, taxes
from pharmacy.ui.common.forms import FormDialog
from pharmacy.ui.common.master_screen import MasterScreen, Row
from pharmacy.ui.common.screens import AppContext


def _field(length: int, text: str = "") -> QLineEdit:
    field = QLineEdit(text)
    field.setMaxLength(length)
    return field


def _combo(items, chosen: int | None = None, empty: str | None = None) -> QComboBox:
    """A drop-down of (id, text); ``empty`` adds a choice of no record."""
    combo = QComboBox()
    _fill_combo(combo, items, chosen, empty)
    return combo


def _fill_combo(combo, items, chosen=None, empty: str | None = None) -> None:
    combo.clear()
    if empty is not None:
        combo.addItem(empty, None)
    for record_id, text in items:
        combo.addItem(text, record_id)
    if chosen is not None:
        combo.setCurrentIndex(combo.findData(chosen))


def _number(value: int, lowest: int, highest: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(lowest, highest)
    box.setValue(value)
    return box


class ProductDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        record: Product | None,
        company_id: int | None,
        parent: QWidget,
    ) -> None:
        verb = "Add" if record is None else "Edit"
        super().__init__(f"{verb} product", self._store, parent)
        self.context = context
        self.record_id = None if record is None else record.id
        if record is not None:
            company_id = record.company_id

        with context.session_factory() as session:
            company_list = [
                (c.id, f"{c.code} {c.name}")
                for c in companies.search_companies(session)
            ]
            tax_list = [(t.id, t.name) for t in taxes.search_taxes(session)]
            category_list = [
                (c.id, c.name) for c in categories.search_categories(session)
            ]
            content_list = [(c.id, c.name) for c in contents.search_contents(session)]
        if not company_list:
            raise InvalidInput("Add a company first, then add its products.")

        def value(name: str, default):
            return default if record is None else getattr(record, name)

        self.company = _combo(company_list, company_id)
        self.code = _field(4)
        self.name = _field(50, value("name", ""))
        self.tax = _combo(tax_list, value("tax_id", None))
        self.hsn = _field(8, value("hsn_code", ""))
        self.mfr = _field(products.MFR_LENGTH, value("mfr", ""))
        self.mfr.setPlaceholderText("Empty: the company's short name")
        self.packing = _field(20, value("packing", ""))
        self.strip_size = _number(value("strip_size", 1), 1, 9999)
        self.division = QComboBox()
        self.category = _combo(category_list, value("category_id", None), "(none)")
        self.content = _combo(content_list, value("content_id", None), "(none)")
        self.rack = _field(10, value("rack_no", ""))
        self.reorder = _number(value("reorder_level", 0), 0, 999_999)
        self.own_code = _field(15, value("company_own_code", ""))
        self.no_expiry = QCheckBox("No expiry date")
        self.no_expiry.setChecked(value("no_expiry", False))
        self.low_margin = QCheckBox("Low margin (listed in less-margin sales)")
        self.low_margin.setChecked(value("low_margin", False))

        self.form.addRow("Company", self.company)
        self.form.addRow("Code" if record else "Item number", self.code)
        for label, widget in (
            ("Name", self.name),
            ("Tax", self.tax),
            ("HSN code", self.hsn),
            ("MFR", self.mfr),
            ("Packing", self.packing),
            ("Strip size", self.strip_size),
            ("Division", self.division),
            ("Category", self.category),
            ("Content", self.content),
            ("Rack number", self.rack),
            ("Reorder level", self.reorder),
            ("Company's own code", self.own_code),
            ("", self.no_expiry),
            ("", self.low_margin),
        ):
            self.form.addRow(label, widget)

        if record is None:
            self.company.currentIndexChanged.connect(self._company_chosen)
            self._company_chosen()
            self.name.setFocus()
        else:
            self.company.setEnabled(False)
            self.code.setMaxLength(7)
            self.code.setText(record.code)
            self.code.setReadOnly(True)
            self._offer_divisions(record.division_id)
            self.form.addRow(
                "Prices (from purchases)",
                QLabel(
                    f"MRP {record.mrp}   Purchase {record.purchase_rate}   "
                    f"Sale {record.sales_rate}   PTR {record.ptr}"
                ),
            )

    def _company_chosen(self) -> None:
        with self.context.session_factory() as session:
            number = products.next_item_number(session, self.company.currentData())
        self.code.setText(number)
        self._offer_divisions(None)

    def _offer_divisions(self, chosen: int | None) -> None:
        with self.context.session_factory() as session:
            found = companies.list_divisions(session, self.company.currentData())
            items = [(d.id, d.name) for d in found]
        _fill_combo(self.division, items, chosen, "(none)")

    def _store(self) -> None:
        if self.tax.currentData() is None:
            raise InvalidInput("Choose the tax code.")
        details = products.ProductDetails(
            name=self.name.text(),
            tax_id=self.tax.currentData(),
            hsn_code=self.hsn.text(),
            mfr=self.mfr.text(),
            packing=self.packing.text(),
            strip_size=self.strip_size.value(),
            division_id=self.division.currentData(),
            category_id=self.category.currentData(),
            content_id=self.content.currentData(),
            rack_no=self.rack.text(),
            reorder_level=self.reorder.value(),
            no_expiry=self.no_expiry.isChecked(),
            company_own_code=self.own_code.text(),
            low_margin=self.low_margin.isChecked(),
        )
        with self.context.session_factory() as session:
            if self.record_id is None:
                products.create_product(
                    session,
                    self.context.user,
                    self.company.currentData(),
                    self.code.text(),
                    details,
                )
            else:
                products.update_product(
                    session, self.context.user, self.record_id, details
                )


class ProductsScreen(MasterScreen):
    title = "Products"
    columns = ("Code", "Name", "Packing", "MRP", "Sale rate", "Stock")

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        with context.session_factory() as session:
            found = companies.search_companies(session)
        self.company = _combo([(c.id, c.name) for c in found], empty="All companies")
        self.company.currentIndexChanged.connect(lambda _index: self.refresh())
        self.filters.addWidget(QLabel("Company"))
        self.filters.addWidget(self.company)
        self.reload()

    def printed_columns(self) -> int:
        return 5  # stock is not part of the product list

    def load(self, session: Session, text: str) -> list[Row]:
        found = products.search_products(session, text, self.company.currentData())
        # Read the companies in one go, for the printed headings.
        session.scalars(
            select(Product)
            .options(selectinload(Product.company))
            .where(Product.id.in_([product.id for product in found]))
        ).all()
        return [
            Row(
                p.id,
                (
                    p.code,
                    p.name,
                    p.packing,
                    str(p.mrp),
                    str(p.sales_rate),
                    str(p.stock),
                ),
                p,
                group=p.company.name,
            )
            for p in found
        ]

    def dialog(self, record) -> ProductDialog:
        return ProductDialog(self.context, record, self.company.currentData(), self)

    def remove(self, session: Session, record_id: int) -> None:
        products.delete_product(session, self.context.user, record_id)
