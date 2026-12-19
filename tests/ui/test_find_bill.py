"""WP07-F1: find a bill, then print, edit and cancel it."""

from decimal import Decimal

from pharmacy.ui.common import messages
from pharmacy.ui.main_window import MainWindow
from pharmacy.ui.views.billing.find_bill import EditBillDialog, FindBillScreen

from .test_billing_screen import rows, saved_bills, screen_with, stock, stocked


def make_bill(qtbot, context, quantity="12"):
    product_id = stocked(context)
    screen = screen_with(qtbot, context)
    screen.customer.setText("walk in")
    screen.choose_item(product_id)
    screen.quantity.setText(quantity)
    screen.add_item()
    screen.save()
    return product_id


def found(qtbot, context):
    screen = FindBillScreen(context)
    qtbot.addWidget(screen)
    screen.table.selectRow(0)
    return screen


def test_search_print_and_payments(qtbot, context, shown, previews):
    make_bill(qtbot, context)
    screen = found(qtbot, context)
    assert rows(screen)[0][1:] == [
        "1",
        "Cash",
        "WALK IN",
        "126.00",
        "126.00",
        "Paid",
    ]
    screen.print_bill()
    assert "GST INVOICE - CASH" in previews[-1]
    assert "PARACIP" in previews[-1] and "Rupees" in previews[-1]
    screen.payments()
    assert shown[-1] == "No receipt paid this bill."

    screen.customer.setText("nobody")
    screen.refresh()
    assert rows(screen) == []
    screen.date_from.setText("yesterday")
    screen.refresh()
    assert shown[-1] == "Enter the from date as DD-MM-YYYY."


def test_edit_keeps_the_number_and_frees_its_own_stock(qtbot, context, shown):
    product_id = make_bill(qtbot, context, "20")  # all the stock there is
    screen = found(qtbot, context)
    dialog = EditBillDialog(context, screen.selected_id())
    qtbot.addWidget(dialog)
    editor = dialog.editor
    assert editor.editing and [r[3] for r in rows(editor)] == ["10", "10"]

    editor.table.selectRow(1)
    editor.remove_item()
    assert editor.totals.text().endswith("Net Rs 105.00")
    assert stock(context, product_id) == 0  # nothing changes before saving
    editor.save()
    assert saved_bills(context) == [(1, Decimal("105.00"), 1)]
    assert stock(context, product_id) == 10


def test_cancel_returns_the_stock_only_after_yes(qtbot, context, monkeypatch):
    product_id = make_bill(qtbot, context)
    screen = found(qtbot, context)
    monkeypatch.setattr(messages, "confirm", lambda parent, text: False)
    screen.cancel()
    assert stock(context, product_id) == 8
    monkeypatch.setattr(messages, "confirm", lambda parent, text: True)
    screen.cancel()
    assert stock(context, product_id) == 20
    assert rows(screen)[0][6] == "Cancelled"


def test_leaving_an_unsaved_bill_asks_first(qtbot, context, monkeypatch):
    product_id = stocked(context)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.open_screen("billing")
    bill = window.pages.currentWidget()
    bill.choose_item(product_id)
    bill.quantity.setText("1")
    bill.add_item()

    monkeypatch.setattr(messages, "confirm", lambda parent, text: False)
    assert not window.open_screen("products")
    window.log_off()
    assert window.pages.currentWidget() is bill and not window.logged_off
    monkeypatch.setattr(messages, "confirm", lambda parent, text: True)
    assert window.open_screen("products")
