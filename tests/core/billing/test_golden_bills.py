"""WP07-T1: replay all 20 anonymised bills through the billing calculator.

The CSVs contain inputs and legacy header totals, not calculated line amounts.
The fixed line expectations below were calculated separately from BR-03/D17;
they do not call the calculator or its money helpers to produce an oracle.
Columns: bill, line, gross, line discount, taxable, CGST, SGST, line total.
"""

from decimal import Decimal

import pytest

from pharmacy.services.billing.calculator import LineInput, calculate_bill
from tests.golden import read_golden

_BILLS = read_golden("bills")
_LINES = read_golden("bill_lines")
_EXPECTED = """
1 1 4650.00 0.00 4650.00 116.25 116.25 4882.50
2 1 2640.00 0.00 2640.00 66.00 66.00 2772.00
3 1 9750.00 0.00 9750.00 243.75 243.75 10237.50
4 1 1200.00 0.00 1200.00 30.00 30.00 1260.00
4 2 648.00 0.00 648.00 16.20 16.20 680.40
4 3 648.00 0.00 648.00 16.20 16.20 680.40
4 4 1848.00 0.00 1848.00 46.20 46.20 1940.40
5 1 1296.00 0.00 1296.00 32.40 32.40 1360.80
5 2 1140.00 0.00 1140.00 28.50 28.50 1197.00
5 3 1512.00 0.00 1512.00 37.80 37.80 1587.60
5 4 2520.00 0.00 2520.00 63.00 63.00 2646.00
5 5 7080.00 0.00 7080.00 177.00 177.00 7434.00
6 1 2016.00 0.00 2016.00 50.40 50.40 2116.80
6 2 2016.00 0.00 2016.00 50.40 50.40 2116.80
7 1 5485.20 0.00 5485.20 137.13 137.13 5759.46
7 2 6924.00 0.00 6924.00 173.10 173.10 7270.20
7 3 3536.40 0.00 3536.40 88.41 88.41 3713.22
7 4 1728.00 0.00 1728.00 43.20 43.20 1814.40
7 5 2083.20 0.00 2083.20 52.08 52.08 2187.36
8 1 7000.00 0.00 7000.00 630.00 630.00 8260.00
9 1 5140.20 0.00 5140.20 128.51 128.51 5397.22
9 2 0.00 0.00 0.00 0.00 0.00 0.00
10 1 10280.40 0.00 10280.40 257.01 257.01 10794.42
10 2 0.00 0.00 0.00 0.00 0.00 0.00
11 1 5900.00 0.00 5900.00 531.00 531.00 6962.00
12 1 3888.00 0.00 3888.00 97.20 97.20 4082.40
13 1 3312.00 0.00 3312.00 198.72 198.72 3709.44
14 1 11419.20 0.00 11419.20 285.48 285.48 11990.16
14 2 10202.40 0.00 10202.40 255.06 255.06 10712.52
14 3 0.00 0.00 0.00 0.00 0.00 0.00
15 1 3980.00 0.00 3980.00 99.50 99.50 4179.00
15 2 796.00 0.00 796.00 19.90 19.90 835.80
15 3 6144.00 0.00 6144.00 153.60 153.60 6451.20
16 1 2160.00 324.00 1836.00 45.90 45.90 1927.80
17 1 2160.00 324.00 1836.00 45.90 45.90 1927.80
18 1 3600.00 540.00 3060.00 76.50 76.50 3213.00
19 1 3432.00 0.00 3432.00 85.80 85.80 3603.60
20 1 6864.00 0.00 6864.00 171.60 171.60 7207.20
20 2 5612.04 0.00 5612.04 140.30 140.30 5892.64
"""
_EXPECTED_LINES = {
    (bill, line): tuple(Decimal(value) for value in amounts)
    for bill, line, *amounts in (row.split() for row in _EXPECTED.strip().splitlines())
}


def test_golden_replay_covers_every_bill_and_line():
    assert len(_BILLS) == 20
    assert {row["bill_no"] for row in _BILLS} == {str(n) for n in range(1, 21)}
    keys = [(row["bill_no"], row["line_no"]) for row in _LINES]
    assert len(keys) == len(set(keys)) == len(_EXPECTED_LINES) == 39
    assert set(keys) == set(_EXPECTED_LINES)


@pytest.mark.parametrize("header", _BILLS, ids=lambda row: f"bill-{row['bill_no']}")
def test_golden_bill_matches_every_line_tax_and_total(header):
    bill_no = header["bill_no"]
    rows = sorted(
        (row for row in _LINES if row["bill_no"] == bill_no),
        key=lambda row: int(row["line_no"]),
    )
    inputs = [
        LineInput(
            quantity=int(row["quantity"]),
            rate=Decimal(row["rate"]),
            cgst_percent=Decimal(row["cgst_percent"]),
            sgst_percent=Decimal(row["sgst_percent"]),
            discount_percent=Decimal(row["discount_percent"]),
        )
        for row in rows
    ]
    bill = calculate_bill(inputs)
    assert len(bill.lines) == len(rows)
    expected_lines = []
    for row, actual in zip(rows, bill.lines, strict=True):
        expected = _EXPECTED_LINES[bill_no, row["line_no"]]
        expected_lines.append(expected)
        assert (
            actual.gross,
            actual.discount,
            actual.taxable,
            actual.cgst,
            actual.sgst,
            actual.total,
        ) == expected, f"bill {bill_no}, line {row['line_no']}"
        # The exported bills have no separate item discount or bill discount.
        assert actual.item_discount == Decimal("0.00")
        assert actual.tax == expected[3] + expected[4]
        if int(row["free"]) > 0:
            assert int(row["quantity"]) == 0
            assert expected == (Decimal("0.00"),) * 6

    taxable = sum((line[2] for line in expected_lines), Decimal("0.00"))
    cgst = sum((line[3] for line in expected_lines), Decimal("0.00"))
    sgst = sum((line[4] for line in expected_lines), Decimal("0.00"))
    amount = sum((line[5] for line in expected_lines), Decimal("0.00"))
    assert (bill.taxable, bill.cgst, bill.sgst) == (taxable, cgst, sgst)
    assert bill.tax == cgst + sgst
    assert bill.amount == amount
    assert bill.bill_discount == Decimal("0.00")
    assert bill.rounding == Decimal(header["rounding"])
    assert bill.net == Decimal(header["net_amount"])
    assert bill.net == amount + bill.rounding
