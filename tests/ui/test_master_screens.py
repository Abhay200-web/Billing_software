"""WP03-F1: the master screens, their forms, access and printed lists."""

import gc

import shiboken6
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QPageSize, QPalette, QPdfWriter
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QWidget

from pharmacy.services.masters import companies, products, taxes
from pharmacy.services.security import users
from pharmacy.services.settings import update_settings
from pharmacy.ui.common import printing
from pharmacy.ui.common.screens import SCREENS, AppContext
from pharmacy.ui.main_window import MainWindow
from pharmacy.ui.views.masters.code_name import CategoriesScreen
from pharmacy.ui.views.masters.companies import CompaniesScreen, DivisionsScreen
from pharmacy.ui.views.masters.products import ProductDialog, ProductsScreen
from pharmacy.ui.views.masters.taxes import TaxesScreen

from .conftest import PASSWORD


def cells(screen):
    table = screen.table
    return [
        [table.item(row, col).text() for col in range(table.columnCount())]
        for row in range(table.rowCount())
    ]


def add_company(context, name="ACME PHARMA", short="ACME"):
    screen = CompaniesScreen(context)
    dialog = screen.dialog(None)
    dialog.fields["name"].setText(name)
    dialog.fields["short_name"].setText(short)
    dialog.submit()
    screen.reload()
    return screen


def test_category_add_edit_search_and_delete(qtbot, context):
    screen = CategoriesScreen(context)
    qtbot.addWidget(screen)
    dialog = screen.dialog(None)
    assert dialog.code.text()  # the next free code is filled in
    dialog.name.setText("syrups")
    dialog.submit()
    screen.reload()
    assert [row[1] for row in cells(screen)] == ["SYRUPS"]

    screen.table.selectRow(0)
    dialog = screen.dialog(screen.selected_row().record)
    assert dialog.code.isReadOnly()
    dialog.name.setText("tablets")
    dialog.submit()
    screen.reload()
    assert [row[1] for row in cells(screen)] == ["TABLETS"]

    screen.search.setText("zzz")
    screen.reload()
    assert cells(screen) == []
    screen.search.clear()
    screen.reload()
    screen.table.selectRow(0)
    screen.delete()
    assert cells(screen) == []


def test_tax_shows_the_split_rates_and_refuses_a_bad_one(qtbot, context, shown):
    screen = TaxesScreen(context)
    qtbot.addWidget(screen)
    before = len(cells(screen))
    dialog = screen.dialog(None)
    dialog.code.setText("G12")
    dialog.name.setText("GST 12")
    dialog.rate.setText("abc")
    dialog.submit()
    assert shown
    dialog.rate.setText("12")
    dialog.submit()
    screen.reload()
    assert len(cells(screen)) == before + 1
    assert ["G12", "GST 12", "6.00", "6.00", "12.00"] in cells(screen)


def test_company_with_divisions_and_a_product(qtbot, context, shown):
    company_screen = add_company(context)
    qtbot.addWidget(company_screen)
    company_id = next(iter(company_screen.rows))

    divisions = DivisionsScreen(context, company_id, "ACME PHARMA")
    qtbot.addWidget(divisions)
    dialog = divisions.dialog(None)
    dialog.name.setText("cardiac")
    dialog.submit()
    divisions.reload()
    assert [row[:2] for row in cells(divisions)] == [["1", "CARDIAC"]]

    screen = ProductsScreen(context)
    qtbot.addWidget(screen)
    dialog = screen.dialog(None)
    assert isinstance(dialog, ProductDialog)
    dialog.name.setText("paracip")
    dialog.hsn.setText("3004")
    dialog.division.setCurrentIndex(1)
    dialog.low_margin.setChecked(True)
    dialog.submit()
    screen.reload()
    assert [row[1] for row in cells(screen)] == ["PARACIP"]
    with context.session_factory() as session:
        saved = products.search_products(session)[0]
        assert saved.low_margin and saved.division_id is not None
        assert saved.mfr == "ACME"

    # A company with a product is in use, so it cannot be deleted.
    company_screen.table.selectRow(0)
    company_screen.delete()
    assert shown[-1] == companies.COMPANY_IN_USE
    assert len(cells(company_screen)) == 1


def test_printed_list_has_shop_name_groups_and_search(qtbot, context, tmp_path):
    with context.session_factory() as session:
        update_settings(session, context.user, {"shop_name": "Sample <Shop>"})
    add_company(context)
    with context.session_factory() as session:
        company = companies.search_companies(session)[0]
        tax = taxes.search_taxes(session)[0]
        for number, name in (("0001", "ALPHA"), ("0002", "BETA")):
            products.create_product(
                session,
                context.user,
                company.id,
                number,
                products.ProductDetails(name=name, tax_id=tax.id, hsn_code="3004"),
            )
    screen = ProductsScreen(context)
    qtbot.addWidget(screen)
    screen.search.setText("alp")
    screen.reload()

    html = screen.printed_html()
    assert "Sample &lt;Shop&gt;" in html
    assert "(search: alp)" in html and "ACME PHARMA" in html
    assert "ALPHA" in html and "BETA" not in html
    assert "Stock" not in html

    # A PDF writer, so the test needs no installed printer.
    writer = QPdfWriter(str(tmp_path / "list.pdf"))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    assert printing.paint_document(html, writer) == 1
    del writer
    assert (tmp_path / "list.pdf").stat().st_size > 0


def test_a_restricted_user_gets_only_the_granted_master_screens(
    qtbot, context, session_factory
):
    with session_factory() as session:
        clerk = users.create_user(
            session, context.user, "clerk", PASSWORD, screens=["products"]
        )
    window = MainWindow(AppContext(session_factory, clerk))
    qtbot.addWidget(window)
    assert window.menu_codes() == ["products"]
    window.open_screen("products")
    assert isinstance(window.pages.currentWidget(), QWidget)
    assert window.pages.currentWidget().title == "Products"
    assert {s.code for s in SCREENS if s.group == "Masters"} == {
        "products",
        "companies",
        "categories",
        "contents",
        "taxes",
        "stores",
    }


def test_printed_text_is_black_even_in_dark_mode(qapp, tmp_path):
    usual = qapp.palette()
    dark = QPalette(usual)
    dark.setColor(QPalette.ColorRole.Text, QColor("white"))
    qapp.setPalette(dark)
    try:
        path = str(tmp_path / "ink.pdf")
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        html = printing.list_html("Shop", "Stores", ["Name"], [("", [["MAIN"]])])
        printing.paint_document(html, writer)
        del writer
    finally:
        qapp.setPalette(usual)
    document = QPdfDocument()
    document.load(path)
    page = document.render(0, QSize(600, 850))
    # The top of the page holds the list; only the page number is lower down.
    assert any(
        page.pixelColor(x, y).alpha() > 128 and page.pixelColor(x, y).lightness() < 100
        for x in range(600)
        for y in range(120)
    )


def test_preview_keeps_its_printer(qapp, monkeypatch):
    """The dialog does not own the printer; a dropped one crashed the program."""
    seen = []

    def run(dialog):
        gc.collect()
        seen.append(shiboken6.isValid(dialog.printer()))

    monkeypatch.setattr(printing, "a4_printer", lambda: QPrinter())
    monkeypatch.setattr(printing.QPrintPreviewDialog, "exec", run)
    printing.preview(None, "<p>x</p>")
    assert seen == [True]
