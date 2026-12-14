"""WP06-T1: stock after cancelling purchase returns and then the purchase.

The single-document cases are in test_changes.py and test_returns.py; these
follow the stock through several documents on two products.
"""

import datetime as dt
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import select

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.masters import products
from pharmacy.services.purchase import entry, returns
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import check_stock

DAY = dt.date(2026, 12, 14)


@pytest.fixture
def bought(migrated_session, user, company, details, purchase_request, purchase_item):
    """Two products, 7 paid and 1 free of each."""
    other = products.create_product(migrated_session, user, company.id, "6", details)
    return entry.save_purchase(
        migrated_session,
        user,
        replace(
            purchase_request,
            items=[purchase_item, replace(purchase_item, product_id=other.id)],
            supplier_invoice_total=Decimal("465.72"),
        ),
    )


def give_back(session, user, purchase, *quantities):
    """Return (paid, free) of each purchase line, in order."""
    items = [
        returns.ReturnItem(line.id, paid, free)
        for line, (paid, free) in zip(purchase.lines, quantities, strict=False)
    ]
    request = returns.ReturnRequest(purchase.id, DAY, items)
    return returns.save_return(session, user, request)


def stock(session, purchase):
    """Stock of each line's batch and product, read again from the database."""
    session.expire_all()
    return [(line.batch.stock, line.product.stock) for line in purchase.lines]


def test_each_cancelled_return_puts_back_only_its_own_stock(
    migrated_session, user, bought
):
    first = give_back(migrated_session, user, bought, (2, 1), (1, 0))
    second = give_back(migrated_session, user, bought, (3, 0))
    assert stock(migrated_session, bought) == [(2, 2), (7, 7)]

    returns.cancel_return(migrated_session, user, first.id)
    assert stock(migrated_session, bought) == [(5, 5), (8, 8)]
    returns.cancel_return(migrated_session, user, second.id)
    assert stock(migrated_session, bought) == [(8, 8), (8, 8)]

    entry.cancel_purchase(migrated_session, user, bought.id)
    assert stock(migrated_session, bought) == [(0, 0), (0, 0)]
    # The history keeps both sides of every document, and they net to nothing.
    moves = migrated_session.scalars(select(StockMovement)).all()
    by_document: dict[tuple, int] = {}
    for move in moves:
        key = (move.batch_id, move.reason, move.reference)
        by_document[key] = by_document.get(key, 0) + move.change
    assert set(by_document.values()) == {0}
    assert len(moves) == 10
    assert check_stock(migrated_session) == []


def test_cancelled_return_comes_back_but_sold_goods_stop_the_purchase_cancel(
    migrated_session, user, bought
):
    saved = give_back(migrated_session, user, bought, (3, 0))
    batch = bought.lines[0].batch
    post(migrated_session, [Movement(batch, -5)], Reason.SALE, "2026/1", DAY)
    migrated_session.commit()

    returns.cancel_return(migrated_session, user, saved.id)
    assert stock(migrated_session, bought) == [(3, 3), (8, 8)]

    with pytest.raises(InvalidInput, match="Only 3 left"):
        entry.cancel_purchase(migrated_session, user, bought.id)
    # The second product was not sold, and it keeps its stock too.
    assert stock(migrated_session, bought) == [(3, 3), (8, 8)]
    assert check_stock(migrated_session) == []
