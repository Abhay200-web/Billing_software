"""WP14-B3: year-end copies opening stock while keeping the prior year's books."""

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.backup import database_path, file_engine
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.billing import Bill
from pharmacy.db.models.masters import Product
from pharmacy.db.models.purchase import Purchase
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Counter
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.reports.uploads import stock_register
from pharmacy.services.billing.bills import BillRequest, SaleItem, save_bill
from pharmacy.services.closing import daily, year_end
from pharmacy.services.masters.products import ProductPrices
from pharmacy.services.purchase import supplier_outstanding
from pharmacy.services.purchase.entry import (
    PurchaseItem,
    PurchaseRequest,
    save_purchase,
)
from pharmacy.services.receipts.receipts import (
    ReceiptRequest,
    amount_owed,
    save_receipt,
)
from pharmacy.services.stock.verification import check_stock
from tests.core.billing import conftest as billing_fixtures
from tests.core.purchase import conftest as purchase_fixtures

CLOSE = dt.date(2027, 3, 31)
OPEN = dt.date(2027, 4, 1)
add, hospital, save = (
    billing_fixtures.add,
    billing_fixtures.hospital,
    billing_fixtures.save,
)
supplier = purchase_fixtures.supplier


def test_ninety_five_units_carry_over_and_the_old_invoices_and_balances_stay_readable(
    migrated_session,
    migrated_engine,
    administrator,
    product,
    add,
    hospital,
    supplier,
    save,
    tmp_path,
):
    first_batch = add("A", 120)
    product.opening_stock = 120
    product.last_month_opening_stock = 100
    product.two_months_ago_opening_stock = 80
    product.last_month_sales = 32
    migrated_session.commit()
    item = PurchaseItem(
        product.id,
        "B",
        dt.date(2030, 1, 31),
        ProductPrices(Decimal(150), Decimal(10), Decimal(100), Decimal(90)),
        15,
    )
    purchase = save_purchase(
        migrated_session,
        administrator,
        PurchaseRequest(
            CLOSE, supplier.id, "MARCH-15", CLOSE, [item], Decimal("157.50")
        ),
        today=CLOSE,
    )
    bill = save(40, bill_date=CLOSE, is_cash=False, customer_id=hospital.id)
    save_receipt(
        migrated_session,
        administrator,
        ReceiptRequest(CLOSE, hospital.id, Decimal(700)),
    )
    assert product.stock == 95

    result = year_end.close_financial_year(
        migrated_session, administrator, CLOSE, tmp_path / "2027-2028"
    )
    assert result.previous_database == database_path(migrated_engine)
    assert result.opens_on == OPEN
    old_engine = file_engine(result.previous_database)
    new_engine = file_engine(result.new_database)
    try:
        with (
            make_session_factory(old_engine)() as old,
            make_session_factory(new_engine)() as new,
        ):
            old_bill = old.get(Bill, bill.id)
            old_invoice = old.get(Purchase, purchase.id)
            assert (old_bill.number, old_bill.bill_date, old_bill.net) == (
                1,
                CLOSE,
                Decimal(4200),
            )
            assert old_invoice.invoice_number == "MARCH-15"
            assert amount_owed(old, hospital.id) == Decimal(3500)
            assert supplier_outstanding.amount_owed(old, supplier.id) == Decimal(
                "157.50"
            )
            assert old.get(Product, product.id).stock == 95
            assert old.get(Product, product.id).opening_stock == 120

            carried = new.get(Product, product.id)
            assert carried.opening_stock == carried.stock == 95
            assert (
                carried.last_month_opening_stock,
                carried.two_months_ago_opening_stock,
                carried.last_month_sales,
            ) == (100, 80, 32)
            [batch_a, batch_b] = new.scalars(select(Batch).order_by(Batch.id))
            assert (batch_a.id, batch_a.entry_date) == (
                first_batch.id,
                first_batch.entry_date,
            )
            assert (batch_a.stock, batch_b.stock) == (80, 15)
            assert check_stock(new) == []
            report = stock_register(new, OPEN, OPEN, product.company_id)
            assert report.rows[0][report.headers.index("Opening")] == 95
            assert daily.current_billing_date(new) == OPEN
            assert new.scalar(select(Bill.id)) is None
            assert new.scalar(select(Purchase.id)) is None
            assert new.scalar(select(Counter.name)) is None

            actor = new.get(User, administrator.id)
            request = BillRequest(
                OPEN, True, [SaleItem(product.id, 1)], customer_id=hospital.id
            )
            next_bill = save_bill(new, actor, request, today=OPEN)
            assert (next_bill.financial_year, next_bill.number, carried.stock) == (
                2027,
                1,
                94,
            )
            assert carried.opening_stock == 95
    finally:
        old_engine.dispose()
        new_engine.dispose()


def test_cannot_close_when_stock_has_already_been_posted_after_the_cutoff(
    migrated_session, administrator, add, save, tmp_path
):
    add("A", 100)
    save(5, bill_date=OPEN)
    destination = tmp_path / "2027-2028"

    with pytest.raises(NotAllowed, match="posted after"):
        year_end.close_financial_year(
            migrated_session, administrator, CLOSE, destination
        )

    assert not destination.exists()


def test_failure_preserves_old_database_and_allows_a_retry(
    migrated_session, administrator, product, add, tmp_path, monkeypatch
):
    add("A", 95)
    destination = tmp_path / "2027-2028"

    def invalid_database(connection):
        raise ValueError("The database integrity check failed.")

    with monkeypatch.context() as patch:
        patch.setattr(year_end, "check_integrity", invalid_database)
        with pytest.raises(InvalidInput, match="integrity check failed"):
            year_end.close_financial_year(
                migrated_session, administrator, CLOSE, destination
            )

    assert not destination.exists()
    assert list(tmp_path.glob(".year-end-*")) == []
    assert product.stock == 95
    assert migrated_session.scalar(select(StockMovement.change)) == 95
    result = year_end.close_financial_year(
        migrated_session, administrator, CLOSE, destination
    )
    assert result.new_database.is_file()
    with pytest.raises(NotAllowed, match="Choose a new folder"):
        year_end.close_financial_year(
            migrated_session, administrator, CLOSE, destination
        )
    assert result.new_database.is_file()


def test_year_end_requires_a_march_cutoff_and_administrator(
    migrated_session, administrator, user, tmp_path
):
    destination = tmp_path / "2027-2028"
    with pytest.raises(InvalidInput, match="31 March"):
        year_end.close_financial_year(
            migrated_session, administrator, OPEN, destination
        )
    with pytest.raises(NotAllowed, match="administrator"):
        year_end.close_financial_year(migrated_session, user, CLOSE, destination)
    assert not destination.exists()


def test_the_new_year_opens_with_the_cash_in_hand_at_the_end_of_the_old_year(
    migrated_session, administrator, product, add, hospital, save, tmp_path
):
    from pharmacy.reports.daybook import daybook
    from pharmacy.services.settings import get_text, update_settings

    add("A", 100)
    update_settings(migrated_session, administrator, {"cash_opening_balance": "1000"})
    cash_bill = save(2, bill_date=CLOSE)  # a cash sale on the last day
    credit_bill = save(1, bill_date=CLOSE, is_cash=False, customer_id=hospital.id)
    save_receipt(
        migrated_session,
        administrator,
        ReceiptRequest(CLOSE, hospital.id, Decimal(50)),
    )
    expected = Decimal(1000) + cash_bill.net + Decimal(50)
    # The credit bill is not cash, and the cash in hand is not today's total only.
    assert credit_bill.net not in (cash_bill.net, Decimal(0))
    assert daybook(migrated_session, OPEN).opening == expected

    result = year_end.close_financial_year(
        migrated_session, administrator, CLOSE, tmp_path / "next"
    )

    new_engine = file_engine(result.new_database)
    try:
        with make_session_factory(new_engine)() as new:
            assert Decimal(get_text(new, "cash_opening_balance")) == expected
            book = daybook(new, OPEN)
            assert book.opening == expected and book.closing == expected
    finally:
        new_engine.dispose()


def test_a_year_with_no_cash_activity_carries_the_old_opening_cash_forward(
    migrated_session, administrator, product, add, tmp_path
):
    from pharmacy.services.settings import get_text, update_settings

    add("A", 5)
    update_settings(migrated_session, administrator, {"cash_opening_balance": "250.5"})
    result = year_end.close_financial_year(
        migrated_session, administrator, CLOSE, tmp_path / "quiet"
    )
    new_engine = file_engine(result.new_database)
    try:
        with make_session_factory(new_engine)() as new:
            assert get_text(new, "cash_opening_balance") == "250.50"
    finally:
        new_engine.dispose()
