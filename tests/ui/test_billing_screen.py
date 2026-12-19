"""WP07-F1 part 1: the new bill screen and its search popups."""

import datetime as dt
from decimal import Decimal

from PySide6.QtCore import Qt
from sqlalchemy import select

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Product
from pharmacy.services.masters import companies, customers, products, taxes
from pharmacy.services.stock import batches
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.ui.common import messages
from pharmacy.ui.views.billing.item_search import (
    CustomerSearchDialog,
    ItemSearchDialog,
)
from pharmacy.ui.views.billing.new_bill import NewBillScreen

PRICES = products.ProductPrices(
    Decimal("20.00"), Decimal("8.00"), Decimal("10.00"), Decimal("12.00")
)


def stocked(context) -> int:
    """PARACIP at 5% GST with two batches of 10, the older one first."""
    with context.session_factory() as session:
        company = companies.create_company(
            session, context.user, "001", companies.CompanyDetails("ACME", "ACME")
        )
        tax = next(t for t in taxes.search_taxes(session) if t.igst_rate == 5)
        product = products.create_product(
            session,
            context.user,
            company.id,
            "0001",
            products.ProductDetails(name="PARACIP", tax_id=tax.id, hsn_code="3004"),
        )
        for name, month in (("OLD", 1), ("NEW", 2)):
            batch = batches.create_batch(
                session,
                product,
                name,
                dt.date(2035, 1, 31),
                PRICES,
                dt.date(2026, month, 1),
            )
            session.flush()
            post(
                session,
                [Movement(batch, 10)],
                Reason.PURCHASE,
                "test",
                dt.date(2026, month, 1),
            )
        session.commit()
        return product.id


def screen_with(qtbot, context) -> NewBillScreen:
    screen = NewBillScreen(context)
    qtbot.addWidget(screen)
    return screen


def rows(screen):
    table = screen.table
    return [
        [table.item(row, col).text() for col in range(table.columnCount())]
        for row in range(table.rowCount())
    ]


def enter(qtbot, field, text):
    field.setText(text)
    qtbot.keyClick(field, Qt.Key.Key_Return)


def saved_bills(context):
    with context.session_factory() as session:
        return [(b.number, b.net, len(b.lines)) for b in session.scalars(select(Bill))]


def stock(context, product_id):
    with context.session_factory() as session:
        return session.get(Product, product_id).stock


def test_a_cash_bill_from_the_keyboard(qtbot, context, shown):
    product_id = stocked(context)
    screen = screen_with(qtbot, context)
    screen.customer.setText("walk in")

    enter(qtbot, screen.product, "0010001")
    assert screen.product.text() == "0010001  PARACIP"
    screen.quantity.setText("12")
    enter(qtbot, screen.discount, "")

    # Two batches, oldest first; 12 x 10.00 plus 5% GST.
    assert [(r[1], r[3], r[9]) for r in rows(screen)] == [
        ("OLD", "10", "105.00"),
        ("NEW", "2", "21.00"),
    ]
    assert screen.totals.text().endswith("Net Rs 126.00")
    assert screen.product.text() == ""  # ready for the next item
    assert stock(context, product_id) == 20  # nothing is taken before saving

    screen.save()
    assert shown[-1] == "Bill 1 saved. Net Rs 126.00."
    assert saved_bills(context) == [(1, Decimal("126.00"), 2)]
    assert stock(context, product_id) == 8
    assert rows(screen) == [] and screen.customer.text() == ""


def test_too_little_stock_is_refused_and_an_item_can_be_removed(qtbot, context, shown):
    product_id = stocked(context)
    screen = screen_with(qtbot, context)
    screen.choose_item(product_id)
    screen.quantity.setText("15")
    screen.add_item()
    assert len(rows(screen)) == 2

    screen.choose_item(product_id)
    screen.quantity.setText("6")
    screen.add_item()
    assert shown and len(screen.items) == 1  # only 5 are left

    screen.quantity.setText("3")
    screen.add_item()
    assert len(screen.items) == 2 and len(rows(screen)) == 3
    screen.table.selectRow(1)  # the second line of the first item
    screen.remove_item()
    assert [(r[1], r[3]) for r in rows(screen)] == [("OLD", "3")]


def test_training_bill_and_bad_entries_save_nothing(qtbot, context, shown, previews):
    product_id = stocked(context)
    screen = screen_with(qtbot, context)
    screen.choose_item(product_id)
    screen.quantity.setText("abc")
    screen.add_item()
    assert shown[-1] == "Enter the quantity as a whole number."

    screen.quantity.setText("2")
    screen.add_item()
    screen.customer.setText("walk in")
    screen.training_bill()
    assert "NOT A BILL" in previews[-1] and "Net Rs 21.00" in previews[-1]

    screen.kind.setCurrentIndex(1)
    screen.save()  # a credit bill needs a customer record
    assert shown[-1] == "Choose a customer for a credit bill."
    assert saved_bills(context) == []
    assert stock(context, product_id) == 20


def test_a_warning_saves_only_after_yes(qtbot, context, shown, monkeypatch):
    product_id = stocked(context)
    with context.session_factory() as session:
        customer = customers.create_customer(
            session,
            context.user,
            "C1",
            customers.CustomerDetails(name="ASHA", credit_limit=Decimal("5.00")),
        )
        customer_id = customer.id
    screen = screen_with(qtbot, context)
    screen.kind.setCurrentIndex(1)
    screen.choose_customer(customer_id)
    screen.choose_item(product_id)
    screen.quantity.setText("2")
    screen.add_item()

    questions = []
    monkeypatch.setattr(
        messages, "confirm", lambda parent, text: questions.append(text) or False
    )
    screen.save()
    assert "credit limit" in questions[0]
    assert saved_bills(context) == [] and len(screen.items) == 1

    monkeypatch.setattr(messages, "confirm", lambda parent, text: True)
    screen.save()
    assert saved_bills(context) == [(1, Decimal("21.00"), 1)]


def test_search_popups(qtbot, context):
    product_id = stocked(context)
    with context.session_factory() as session:
        customers.create_customer(
            session, context.user, "C1", customers.CustomerDetails(name="ASHA")
        )
    items = ItemSearchDialog(context, "para")
    qtbot.addWidget(items)
    assert items.batches.rowCount() == 2
    items.batches.selectRow(1)
    items.choose(batch=True)
    assert items.product_id == product_id and items.batch_id is not None

    people = CustomerSearchDialog(context, "ash")
    qtbot.addWidget(people)
    qtbot.keyClick(people.search, Qt.Key.Key_Return)
    assert people.customer_id is not None
