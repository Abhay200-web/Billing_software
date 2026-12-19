"""WP05-F1: batch, stock verification and product transfer screens."""

import datetime as dt
from decimal import Decimal

from pharmacy.services.masters import companies, products, taxes
from pharmacy.services.stock import batches, verification
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.ui.common import messages
from pharmacy.ui.views.stock.batches import (
    BatchDialog,
    BatchesScreen,
    LockDialog,
    SplitDialog,
)
from pharmacy.ui.views.stock.transfer import TransferScreen
from pharmacy.ui.views.stock.verification import COUNTED, VerificationScreen

PRICES = products.ProductPrices(
    Decimal("20.00"), Decimal("12.00"), Decimal("15.00"), Decimal("16.00")
)


def stocked(context, quantity=10):
    """One company with one product and one batch holding stock."""
    with context.session_factory() as session:
        company = companies.create_company(
            session, context.user, "001", companies.CompanyDetails("ACME", "ACME")
        )
        tax = taxes.search_taxes(session)[0]
        product = products.create_product(
            session,
            context.user,
            company.id,
            "0001",
            products.ProductDetails(name="PARACIP", tax_id=tax.id, hsn_code="3004"),
        )
        batch = batches.create_batch(
            session,
            product,
            "B1",
            dt.date(2030, 1, 31),
            PRICES,
            dt.date(2026, 1, 1),
        )
        session.flush()
        post(
            session,
            [Movement(batch, quantity)],
            Reason.PURCHASE,
            "test",
            dt.date(2026, 1, 1),
        )
        session.commit()
        return company.id


def cells(screen):
    table = screen.table
    return [
        [table.item(row, col).text() for col in range(table.columnCount())]
        for row in range(table.rowCount())
    ]


def batch_screen(qtbot, context):
    screen = BatchesScreen(context)
    qtbot.addWidget(screen)
    screen.picker.search.setText("para")
    screen.picker.refresh()
    screen.table.selectRow(0)
    return screen


def test_batch_edit_split_lock_and_unlock(qtbot, context, shown):
    stocked(context)
    screen = batch_screen(qtbot, context)
    assert cells(screen)[0][:4] == ["B1", "01-30", "01-01-2026", "10"]

    dialog = BatchDialog(context, screen.selected_batch(), screen)
    dialog.batch_no.setText("b1a")
    dialog.expiry.setText("06-31")
    dialog.prices["mrp"].setText("abc")
    dialog.submit()
    assert shown[-1] == "Enter the MRP as a number."
    dialog.prices["mrp"].setText("22.50")
    dialog.submit()
    screen.reload()
    assert cells(screen)[0][:2] == ["B1A", "06-31"]
    assert cells(screen)[0][4] == "22.50"

    split = SplitDialog(context, screen.selected_batch(), screen)
    split.quantity.setValue(4)
    split.new_batch_no.setText("B2")
    split.submit()
    screen.reload()
    assert [(row[0], row[3]) for row in cells(screen)] == [("B1A", "6"), ("B2", "4")]

    screen.table.selectRow(0)
    lock = LockDialog(context, screen.selected_batch(), screen)
    lock.reason.setText("recall")
    lock.submit()
    screen.reload()
    assert cells(screen)[0][8] == "RECALL"
    BatchDialog(context, screen.selected_batch(), screen).submit()
    assert "is locked" in shown[-1]
    screen.unlock()
    assert cells(screen)[0][8] == ""


def test_count_corrects_the_stock_after_asking(qtbot, context, shown, monkeypatch):
    stocked(context)
    screen = VerificationScreen(context)
    qtbot.addWidget(screen)
    screen.open_list()
    assert cells(screen) == [["0010001", "PARACIP", "B1", "01-30", "10", ""]]

    screen.save()
    assert shown[-1] == "Type the counted quantity of at least one batch."
    screen.table.item(0, COUNTED).setText("x")
    screen.save()
    assert shown[-1].startswith("Enter a whole number")

    screen.table.item(0, COUNTED).setText("7")
    monkeypatch.setattr(messages, "confirm", lambda parent, text: False)
    screen.save()
    with context.session_factory() as session:
        company_id = screen.company.currentData()
        assert verification.count_lines(session, company_id)[0].stock == 10

    monkeypatch.setattr(messages, "confirm", lambda parent, text: True)
    screen.save()
    assert cells(screen)[0][4:] == ["7", ""]
    screen.check()
    assert shown[-1] == "The stock records are correct."


def test_count_list_leaves_out_empty_batches_unless_asked(context):
    company_id = stocked(context, quantity=10)
    with context.session_factory() as session:
        line = verification.count_lines(session, company_id)[0]
        verification.count_stock(
            session,
            context.user,
            [verification.BatchCount(line.batch_id, 10, 0)],
            dt.date(2026, 2, 1),
        )
        assert verification.count_lines(session, company_id) == []
        assert len(verification.count_lines(session, company_id, include_empty=True))


def test_transfer_one_product_and_then_all(qtbot, context, shown):
    stocked(context)
    with context.session_factory() as session:
        companies.create_company(
            session, context.user, "002", companies.CompanyDetails("ZEN", "ZEN")
        )
    screen = TransferScreen(context)
    qtbot.addWidget(screen)
    screen.move_product()
    assert shown[-1] == "Find the product to move first."

    screen.picker.search.setText("para")
    screen.picker.refresh()
    screen.target.setCurrentIndex(1)
    screen.move_product()
    assert cells(screen) == [["0010001", "0020001", "PARACIP"]]
    assert screen.picker.found.currentItem().text().startswith("0020001")

    screen.source.setCurrentIndex(1)
    screen.whole_target.setCurrentIndex(0)
    screen.move_company()
    assert cells(screen)[1][:2] == ["0020001", "0010001"]
    assert shown[-1] == "1 products moved."
