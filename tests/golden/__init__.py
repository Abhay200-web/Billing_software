"""Anonymised examples from the legacy program (WP00-7, decision D12).

Made by scripts/export_golden.py. Do not edit the CSV files by hand.
Amounts are in rupees. Read a file with ``read_golden("bills")``.

bills, bill_lines: net_amount is the total of the lines by BR-03, plus
    rounding, which brings it to a whole rupee (BR-04). All bills are credit
    bills. Free items have their own line with quantity 0.
receipts, receipt_lines: the bills paid are from another year, so they are
    not in bills.csv. balance_before is the balance before this receipt.
stock_batches, stock_sales: 5 products. received minus what was sold is the
    stock. Every sale took the oldest batch (BR-01). Lines with the same
    product and sale_no were on one bill.
"""

import csv
from pathlib import Path


def read_golden(name: str) -> list[dict[str, str]]:
    path = Path(__file__).with_name(f"{name}.csv")
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))
