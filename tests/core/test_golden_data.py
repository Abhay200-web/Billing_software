"""WP00-7: the anonymised examples are complete, add up, and name nobody."""

from collections import defaultdict
from decimal import Decimal

from pharmacy.common.money import percentage, round_rupees
from scripts.export_golden import find_real_details, made_up_customer
from tests.golden import read_golden


def total(rows: list[dict[str, str]], column: str) -> Decimal:
    return sum((Decimal(row[column]) for row in rows), Decimal(0))


def grouped(name: str, key: str) -> dict[str, list[dict[str, str]]]:
    groups = defaultdict(list)
    for row in read_golden(name):
        groups[row[key]].append(row)
    return groups


def test_bills_add_up_to_the_whole_rupee():
    bills, lines = read_golden("bills"), grouped("bill_lines", "bill_no")
    assert len(bills) == 20
    for bill in bills:
        amount = Decimal(0)
        for line in lines[bill["bill_no"]]:
            gross = Decimal(line["quantity"]) * Decimal(line["rate"])
            discount = percentage(gross, line["discount_percent"])
            taxable = round_rupees(gross - discount)
            amount += taxable
            amount += percentage(taxable, line["cgst_percent"])
            amount += percentage(taxable, line["sgst_percent"])
        net = Decimal(bill["net_amount"])
        assert net == net.to_integral_value()
        assert amount + Decimal(bill["rounding"]) == net, bill
        assert Decimal("-0.50") < net - amount <= Decimal("0.50"), bill


def test_receipts_add_up():
    receipts, lines = read_golden("receipts"), grouped("receipt_lines", "receipt_no")
    assert len(receipts) == 10
    for receipt in receipts:
        own = lines[receipt["receipt_no"]]
        assert total(own, "received") == Decimal(receipt["total"])


def test_stock_is_received_minus_sold():
    batches, sales = read_golden("stock_batches"), grouped("stock_sales", "batch_ref")
    assert len({batch["product_code"] for batch in batches}) == 5
    for batch in batches:
        own = sales[batch["batch_ref"]]
        sold = total(own, "quantity") + total(own, "free")
        assert Decimal(batch["received"]) - sold == Decimal(batch["stock"])


def test_every_customer_is_made_up():
    customers = read_golden("customers")
    assert customers == [made_up_customer(n) for n in range(1, len(customers) + 1)]
    known = {customer["customer"] for customer in customers}
    used = {row["customer"] for row in read_golden("bills") + read_golden("receipts")}
    assert used == known


def test_search_finds_real_details_whole_or_in_part(monkeypatch):
    monkeypatch.setattr(
        "scripts.export_golden.PRIVATE_COLUMNS", {"PEOPLE": "NAME PHONE"}
    )
    source = {"PEOPLE": [{"NAME": "Sample Clinic", "PHONE": "12345 67890"}]}
    assert find_real_details("C01,TEST CUSTOMER 01,100", [source]) == set()
    assert "CLINIC" in find_real_details("C01,The clinic,100", [source])
    assert "67890" in find_real_details("C01,67890", [source])
