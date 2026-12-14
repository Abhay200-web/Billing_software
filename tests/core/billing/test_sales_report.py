"""WP11-B1 and B2: the lines, bills and totals of the sales reports."""

import datetime as dt
from dataclasses import replace
from types import SimpleNamespace

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.sales import (
    SalesFilter,
    add_up,
    add_up_bills,
    sales_bills,
    sales_lines,
    total_by,
)
from pharmacy.services.billing.bills import SaleItem, cancel_bill
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.parties import create_route, create_salesman
from pharmacy.services.masters.products import (
    ProductPrices,
    create_product,
    update_product,
)
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from tests.core.billing.conftest import FAR, TODAY, money

DAY = dt.timedelta(days=1)


@pytest.fixture
def shop(migrated_session, user, product, details, add, save, hospital):
    """Two companies, two salesmen, two routes and one cancelled bill."""
    session = migrated_session
    other = create_company(session, user, "13", CompanyDetails("Other Labs", "OTHER"))
    second = create_product(session, user, other.id, "1", details)
    prices = ProductPrices(money("150"), money("80"), money("200"), money("90"))
    batch = create_batch(session, second, "B2", FAR, prices, TODAY)
    post(session, [Movement(batch, 50)], Reason.PURCHASE, "P2", TODAY)
    session.commit()
    add("A1", 50)  # Sample Pharma, at Rs 100 and 5% GST

    ravi = create_salesman(session, user, "1", "Ravi")
    anu = create_salesman(session, user, "2", "Anu")
    town = create_route(session, user, "1", "Town")
    coast = create_route(session, user, "2", "Coast")

    both = save(
        items=[SaleItem(product.id, 2), SaleItem(second.id, 1)],
        salesman_id=ravi.id,
        route_id=town.id,
        customer_id=hospital.id,
    )
    cancel_bill(session, user, save(7, salesman_id=ravi.id).id)
    later = save(1, salesman_id=anu.id, route_id=coast.id)

    return SimpleNamespace(
        company=product.company,
        other=other,
        hospital=hospital,
        ravi=ravi,
        anu=anu,
        coast=coast,
        both=both,
        later=later,
    )


def find(session, **wanted):
    wanted = {"date_from": TODAY, "date_to": TODAY} | wanted
    return sales_lines(session, SalesFilter(**wanted))


def sold(rows) -> list[tuple[int, int]]:
    """(bill number, quantity) of each line."""
    return [(row.bill.number, row.line.quantity) for row in rows]


def test_cancelled_bills_and_other_dates_are_left_out(migrated_session, shop):
    everything = sold(find(migrated_session))

    assert everything == [
        (shop.both.number, 2),
        (shop.both.number, 1),
        (shop.later.number, 1),
    ]
    assert find(migrated_session, date_from=TODAY + DAY, date_to=TODAY + DAY) == []
    assert find(migrated_session, date_from=TODAY - DAY, date_to=TODAY - DAY) == []


def test_each_filter_and_a_combination(migrated_session, shop):
    def numbers(**wanted):
        return sold(find(migrated_session, **wanted))

    first, later = shop.both.number, shop.later.number
    assert numbers(company_id=shop.other.id) == [(first, 1)]
    assert numbers(customer_id=shop.hospital.id) == [(first, 2), (first, 1)]
    assert numbers(salesman_id=shop.anu.id) == [(later, 1)]
    assert numbers(route_id=shop.coast.id) == [(later, 1)]
    assert numbers(salesman_id=shop.ravi.id, company_id=shop.company.id) == [(first, 2)]
    assert numbers(salesman_id=shop.anu.id, company_id=shop.other.id) == []


def test_totals_by_company_match_the_bills(migrated_session, shop):
    rows = find(migrated_session)

    by_company = total_by(rows, lambda row: row.product.company.name)

    assert {name: total.total for name, total in by_company.items()} == {
        "SAMPLE PHARMA": money("315.00"),
        "OTHER LABS": money("210.00"),
    }
    everything = add_up(rows)
    assert (everything.quantity, everything.taxable, everything.tax) == (
        4,
        money("500.00"),
        money("25.00"),
    )
    bills = (shop.both, shop.later)
    assert everything.total == sum(bill.net - bill.rounding for bill in bills)


def test_line_discounts_are_counted_and_the_bill_discount_is_not(
    migrated_session, product, add, save
):
    add("A1", 10)
    item = SaleItem(product.id, 2, item_discount_percent=money("10"))
    bill = save(items=[item], bill_discount=money("20"))

    total = add_up(find(migrated_session))

    assert (total.gross, total.discount, total.taxable) == (
        money("200.00"),
        money("20.00"),
        money("180.00"),
    )
    assert total.total == bill.net - bill.rounding + bill.bill_discount


def test_nothing_sold_adds_up_to_zero():
    total = add_up([])

    assert (total.quantity, total.total) == (0, money("0.00"))


def bills_of(session, **wanted):
    wanted = {"date_from": TODAY, "date_to": TODAY} | wanted
    include_cancelled = wanted.pop("include_cancelled", False)
    return sales_bills(
        session, SalesFilter(**wanted), include_cancelled=include_cancelled
    )


def test_cash_and_credit_sales_list_cancelled_bills_but_do_not_add_them(
    migrated_session, shop
):
    session = migrated_session
    every = bills_of(session, include_cancelled=True)

    total = add_up_bills(every)

    assert [bill.is_cancelled for bill in every] == [False, True, False]
    assert (total.bills, total.cancelled) == (2, 1)
    assert (total.first_number, total.last_number) == (every[0].number, every[2].number)
    assert total.cash == total.net == shop.both.net + shop.later.net
    assert total.credit == money("0.00")
    assert [bill.id for bill in bills_of(session)] == [shop.both.id, shop.later.id]
    assert bills_of(session, is_cash=False) == []
    assert find(session, is_cash=False) == []


def test_ledger_register_and_customer_reports(migrated_session, shop):
    bills = bills_of(migrated_session)
    lines = find(migrated_session)

    # Daily sales ledger, and the cash and credit sales register.
    by_day = total_by(bills, lambda bill: bill.bill_date, add_up_bills)
    assert by_day == {TODAY: add_up_bills(bills)}

    # Sales register by tax rate.
    by_rate = total_by(
        lines,
        lambda row: (
            row.bill.bill_date,
            row.line.cgst_percent + row.line.sgst_percent,
        ),
    )
    assert by_rate == {(TODAY, money("5.00")): add_up(lines)}

    # Customer-wise sales: a cash sale with no customer record is under None.
    by_customer = total_by(bills, lambda bill: bill.customer_id, add_up_bills)
    assert {key: total.net for key, total in by_customer.items()} == {
        shop.hospital.id: shop.both.net,
        None: shop.later.net,
    }


def test_billwise_salesman_region_and_product_reports(migrated_session, shop):
    lines = find(migrated_session)

    def quantities(key):
        return {name: total.quantity for name, total in total_by(lines, key).items()}

    assert quantities(lambda row: row.bill.number) == {
        shop.both.number: 3,
        shop.later.number: 1,
    }
    assert quantities(lambda row: row.bill.salesman_id) == {
        shop.ravi.id: 3,
        shop.anu.id: 1,
    }
    assert sorted(quantities(lambda row: row.bill.route_id).values()) == [1, 3]
    # Company-wise average sales: the quantity sold of each product.
    assert sorted(quantities(lambda row: row.product.id).values()) == [1, 3]
    # Customer-wise product-wise.
    assert len(quantities(lambda row: (row.bill.customer_id, row.product.id))) == 3


def test_a_bill_report_cannot_be_limited_to_a_company(migrated_session, shop):
    with pytest.raises(InvalidInput):
        bills_of(migrated_session, company_id=shop.other.id)


def test_less_margin_sales_list_only_ticked_products(
    migrated_session, user, product, details, shop
):
    assert find(migrated_session, low_margin=True) == []

    update_product(
        migrated_session, user, product.id, replace(details, low_margin=True)
    )

    assert sold(find(migrated_session, low_margin=True)) == [
        (shop.both.number, 2),
        (shop.later.number, 1),
    ]
    with pytest.raises(InvalidInput):
        bills_of(migrated_session, low_margin=True)
