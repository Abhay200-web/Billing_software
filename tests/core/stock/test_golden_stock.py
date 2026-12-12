"""WP05-T1: legacy stock replays and hand-worked FIFO/posting cases.

Source CSVs are read unchanged. Stock is created only through posting services.
See docs/STOCK_GOLDEN_CASES.md for the independently worked expected numbers.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters.companies import CompanyDetails, create_company
from pharmacy.services.masters.products import ProductPrices, create_product
from pharmacy.services.stock.allocation import allocate
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import check_stock
from tests.golden import read_golden

TODAY = date(2026, 12, 12)
# Product, total received, total sold, remaining batch quantities in entry order.
REPLAYS = [
    ("2180003", 23, 17, [0, 0, 0, 0, 6]),
    ("2240048", 108, 96, [0, 0, 0, 12]),
    ("2180002", 12, 12, [0, 0, 0, 0]),
    ("2570006", 84, 60, [0, 0, 24]),
    ("2570015", 96, 72, [0, 0, 24]),
]
# Product, paid, free, expected (fixture batch_ref, paid, free), total left.
FIFO_CASES = [
    ("2180003", 5, 0, [(1, 5, 0)], 18),
    ("2180003", 6, 0, [(1, 5, 0), (2, 1, 0)], 17),
    ("2180003", 12, 1, [(1, 5, 0), (2, 2, 0), (3, 2, 0), (4, 2, 0), (5, 1, 1)], 10),
    ("2240048", 13, 0, [(6, 12, 0), (7, 1, 0)], 95),
    ("2240048", 37, 0, [(6, 12, 0), (7, 24, 0), (8, 1, 0)], 71),
    ("2180002", 3, 0, [(10, 1, 0), (11, 2, 0)], 9),
    ("2180002", 10, 1, [(10, 1, 0), (11, 2, 0), (12, 5, 0), (13, 2, 1)], 1),
    ("2570006", 40, 0, [(14, 36, 0), (15, 4, 0)], 44),
    ("2570015", 49, 0, [(17, 24, 0), (18, 24, 0), (19, 1, 0)], 47),
    ("2570015", 23, 3, [(17, 23, 1), (18, 0, 2)], 70),
]


@pytest.fixture
def golden_product(migrated_session, user, details):
    def make(code):
        company_code = code[:3]
        company = create_company(
            migrated_session,
            user,
            company_code,
            CompanyDetails(f"Fixture company {company_code}", company_code),
        )
        product = create_product(
            migrated_session,
            user,
            company.id,
            code[3:],
            replace(details, name=f"Fixture product {code}"),
        )
        rows = [r for r in read_golden("stock_batches") if r["product_code"] == code]
        return product, rows

    return make


def receive(session, product, rows):
    batches = {}
    with unit_of_work(session):
        # Reverse insertion deliberately: FIFO must follow entry dates, not ids.
        for row in reversed(rows):
            entered = date.fromisoformat(row["entry_date"])
            prices = ProductPrices(
                *(
                    Decimal(row[key])
                    for key in ("mrp", "purchase_rate", "sales_rate", "ptr")
                )
            )
            batch = create_batch(
                session,
                product,
                row["batch_no"],
                date.fromisoformat(row["expiry"]),
                prices,
                entered,
            )
            ref = int(row["batch_ref"])
            post(
                session,
                [Movement(batch, int(row["received"]))],
                Reason.PURCHASE,
                f"G-{ref}",
                entered,
            )
            batches[ref] = batch
    return batches


def stock_snapshot(engine):
    with Session(engine) as reader:
        batches = list(reader.execute(select(Batch.id, Batch.stock).order_by(Batch.id)))
        products = list(
            reader.execute(select(Product.id, Product.stock).order_by(Product.id))
        )
        count = reader.scalar(select(func.count()).select_from(StockMovement))
        assert check_stock(reader) == []
        return batches, products, count


@pytest.mark.parametrize(
    "code,received,sold,final", REPLAYS, ids=[r[0] for r in REPLAYS]
)
def test_legacy_receipts_and_sales_replay(
    migrated_session, migrated_engine, golden_product, code, received, sold, final
):
    product, rows = golden_product(code)
    sales = [r for r in read_golden("stock_sales") if r["product_code"] == code]
    grouped = defaultdict(list)
    for row in sales:
        grouped[(row["date"], int(row["sale_no"]))].append(row)
    pending = list(rows)
    batches = {}
    assert sum(int(r["received"]) for r in rows) == received
    assert sum(int(r["quantity"]) + int(r["free"]) for r in sales) == sold
    for (day, sale_no), lines in sorted(grouped.items()):
        due = [r for r in pending if r["entry_date"] <= day]
        batches.update(receive(migrated_session, product, due))
        pending = [r for r in pending if r not in due]
        ref_by_id = {batch.id: ref for ref, batch in batches.items()}
        quantity = sum(int(r["quantity"]) for r in lines)
        free = sum(int(r["free"]) for r in lines)
        allocation = allocate(
            migrated_session,
            product,
            quantity,
            date.fromisoformat(day),
            free_quantity=free,
        )
        assert [
            (ref_by_id[s.batch.id], s.quantity, s.free_quantity)
            for s in allocation.slices
        ] == [(int(r["batch_ref"]), int(r["quantity"]), int(r["free"])) for r in lines]
        with unit_of_work(migrated_session):
            post(
                migrated_session,
                [
                    Movement(s.batch, -s.quantity - s.free_quantity)
                    for s in allocation.slices
                ],
                Reason.SALE,
                f"S-{sale_no}",
                date.fromisoformat(day),
            )
        with Session(migrated_engine) as reader:
            assert check_stock(reader) == []
    batches.update(receive(migrated_session, product, pending))
    with Session(migrated_engine) as reader:
        assert [
            reader.get(Batch, batches[int(r["batch_ref"])].id).stock for r in rows
        ] == final
        assert [int(r["stock"]) for r in rows] == final
        assert reader.get(Product, product.id).stock == received - sold == sum(final)
        assert reader.scalar(select(func.count()).select_from(StockMovement)) == len(
            rows
        ) + len(sales)
        assert check_stock(reader) == []


@pytest.mark.parametrize("code,paid,free,expected,left", FIFO_CASES)
def test_hand_worked_fifo_and_posting(
    migrated_session, migrated_engine, golden_product, code, paid, free, expected, left
):
    product, rows = golden_product(code)
    batches = receive(migrated_session, product, rows)
    ref_by_id = {batch.id: ref for ref, batch in batches.items()}
    before = stock_snapshot(migrated_engine)
    allocation = allocate(migrated_session, product, paid, TODAY, free_quantity=free)
    assert [
        (ref_by_id[s.batch.id], s.quantity, s.free_quantity) for s in allocation.slices
    ] == expected
    assert (allocation.short_expiry, allocation.urgent_expiry) == (False, False)
    assert (
        stock_snapshot(migrated_engine) == before
    )  # allocation changes no stock/history
    with unit_of_work(migrated_session):
        post(
            migrated_session,
            [
                Movement(s.batch, -s.quantity - s.free_quantity)
                for s in allocation.slices
            ],
            Reason.SALE,
            "GOLDEN",
            TODAY,
        )
    used = {ref: quantity + gift for ref, quantity, gift in expected}
    with Session(migrated_engine) as reader:
        for row in rows:
            ref = int(row["batch_ref"])
            assert reader.get(Batch, batches[ref].id).stock == int(
                row["received"]
            ) - used.get(ref, 0)
        assert reader.get(Product, product.id).stock == left
        assert reader.scalar(select(func.count()).select_from(StockMovement)) == len(
            rows
        ) + len(expected)
        assert check_stock(reader) == []


def test_cross_product_failure_rolls_back_all_golden_stock(
    migrated_session, migrated_engine, golden_product
):
    first, first_rows = golden_product("2180003")
    second, second_rows = golden_product("2240048")
    a = receive(migrated_session, first, first_rows)[1]
    b = receive(migrated_session, second, second_rows)[6]
    before = stock_snapshot(migrated_engine)
    with pytest.raises(InvalidInput), unit_of_work(migrated_session):
        post(
            migrated_session,
            [Movement(a, -1), Movement(b, -13)],
            Reason.SALE,
            "FAILED",
            TODAY,
        )
    assert stock_snapshot(migrated_engine) == before


def test_document_failure_after_posting_rolls_back_golden_stock(
    migrated_session, migrated_engine, golden_product
):
    product, rows = golden_product("2570015")
    batches = receive(migrated_session, product, rows)
    before = stock_snapshot(migrated_engine)
    with pytest.raises(RuntimeError), unit_of_work(migrated_session):
        post(
            migrated_session, [Movement(batches[17], -24)], Reason.SALE, "FAILED", TODAY
        )
        raise RuntimeError("document save failed")
    assert stock_snapshot(migrated_engine) == before
