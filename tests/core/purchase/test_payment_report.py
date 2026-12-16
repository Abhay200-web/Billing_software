"""WP09-B3: the report of payments made to suppliers."""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

from pharmacy.reports.payments import HEADERS, payment_table
from pharmacy.services.masters.suppliers import SupplierDetails, create_supplier
from pharmacy.services.purchase import entry, payments
from pharmacy.services.purchase.payments import PaymentMode, PaymentPart
from tests.core.purchase import test_supplier_payments as shared

purchases = shared.purchases
payment_request = shared.payment_request
bank = shared.bank

D = Decimal
DAY = shared.DAY
NEXT = DAY + dt.timedelta(days=1)


def column(table, name):
    return [row[HEADERS.index(name)] for row in table.rows]


def test_dates_cheque_details_totals_and_cancelled_payments(
    migrated_session, user, purchases, payment_request, bank
):
    first, second = purchases
    payments.save_payment(migrated_session, user, payment_request)
    payments.save_payment(
        migrated_session,
        user,
        replace(
            payment_request,
            payment_date=NEXT,
            amount=D("750.50"),
            parts=[
                PaymentPart(first.id, D("500.00")),
                PaymentPart(second.id, D("250.50")),
            ],
            mode=PaymentMode.CHEQUE,
            cheque_number="000123",
            cheque_date=NEXT,
            account_id=bank.id,
        ),
    )
    cancelled = payments.save_payment(
        migrated_session, user, replace(payment_request, payment_date=NEXT)
    )
    payments.cancel_payment(migrated_session, user, cancelled.id)

    table = payment_table(migrated_session, DAY, NEXT)
    name = first.supplier_name
    assert column(table, "Supplier") == [name, name, f"TOTAL {name}", "TOTAL"]
    assert column(table, "Amount") == [D(2000), D("750.50"), D("2750.50"), D("2750.50")]
    cheque = dict(zip(HEADERS, table.rows[1], strict=True))
    assert cheque["Mode"] == "Cheque"
    assert cheque["Cheque/DD no"] == "000123"
    assert cheque["Bank"] == "EXAMPLE BANK"
    assert cheque["Purchases paid"] == (
        f"{first.number} (INV-1): 500.00; {second.number} (INV-2): 250.50"
    )
    assert column(payment_table(migrated_session, DAY, DAY), "Amount")[-1] == D(2000)
    assert column(payment_table(migrated_session, NEXT, NEXT), "Amount")[-1] == D(
        "750.50"
    )


def test_suppliers_are_grouped_and_can_be_chosen_alone(
    migrated_session, user, purchases, payment_request, purchase_request
):
    other = create_supplier(
        migrated_session,
        user,
        "2",
        SupplierDetails("Another supplier", gstin="32" + "1" * 13),
    )
    bought = entry.save_purchase(
        migrated_session, user, replace(purchase_request, supplier_id=other.id)
    )
    payments.save_payment(migrated_session, user, payment_request)
    payments.save_payment(
        migrated_session,
        user,
        replace(
            payment_request,
            supplier_id=other.id,
            amount=D(100),
            parts=[PaymentPart(bought.id, D(100))],
        ),
    )

    table = payment_table(migrated_session, DAY, DAY)
    first_name, other_name = purchases[0].supplier_name, bought.supplier_name
    assert column(table, "Supplier") == [
        other_name,
        f"TOTAL {other_name}",
        first_name,
        f"TOTAL {first_name}",
        "TOTAL",
    ]
    assert column(table, "Amount")[-1] == D(2100)
    alone = payment_table(migrated_session, DAY, DAY, supplier_id=other.id)
    assert column(alone, "Amount") == [D(100), D(100), D(100)]


def test_no_payments_gives_only_a_zero_total(migrated_session):
    table = payment_table(migrated_session, DAY, DAY)
    assert column(table, "Supplier") == ["TOTAL"]
    assert column(table, "Amount") == [D("0.00")]
