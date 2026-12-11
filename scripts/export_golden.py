"""Make the anonymised test data in tests/golden/ (WP00-7, decision D12).

    python scripts/export_golden.py --current DATAS.MDB --receipts "OLD DATAS.MDB"

--current gives the bills and the stock. --receipts gives the receipts. Both
files are copied to a temporary folder first, and only the copies are opened,
read only.

Only the columns named here are exported. Customers are replaced by made-up
ones, and bills and receipts get new numbers. Before anything is written, the
result is searched for every real name, address, phone, GSTIN, licence number
and email in both files. If one is found, nothing is written.
"""

import argparse
import csv
import io
import logging
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path

import pyodbc

from pharmacy.common.money import percentage, round_rupees

logger = logging.getLogger("export_golden")

GOLDEN_FOLDER = Path(__file__).resolve().parents[1] / "tests" / "golden"
BILLS, RECEIPTS, PRODUCTS = 20, 10, 5
# Receipts pay bills from another year. Their numbers start after the 20 bills.
FIRST_RECEIPT_BILL_NO = 101

# Where real details are stored.
PRIVATE_COLUMNS = {
    "CUSTOMERMASTER": (
        "NAME ADD1 ADD2 ADD3 PLACE PINCODE PHONENO DLNO1 DLNO2 KGSTNO CSTNO "
        "NAMEPLACE EMAILID GSTNO"
    ),
    "SUPPLIERMASTER": "NAME ADD1 ADD2 ADD3 PHONENO KGSTNO CSTNO",
    "SALESMANMASTER": "NAME PLACE",
    "ROUTEMASTER": "ROUTE",
    "ACCMASTER": "NAME",
    "USERMASTER": "USERNAME PASSWORD",
    "BILLMASTER": "CUNAME CUADD1 CUADD2 CUADD3 CUPHONE GSTNO USERNAME",
    "CONFIG": (
        "CNAME CADD1 CADD2 PHONENO FAX CST KGST DL1 DL2 SHOPNAME SHOPADD1 SHOPADD2 "
        "SHOPADD3 SHOPPHONE1 SHOPPHONE2 SHOPGSTNO SHOPDLNO1 SHOPDLNO2"
    ),
}

Row = dict[str, object]
Files = dict[str, list[Row]]


def read_tables(database: Path, names: Iterable[str]) -> dict[str, list[Row]]:
    """Read whole tables from a temporary copy of a legacy database."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "copy.mdb"
        shutil.copyfile(database, copy)
        connection = pyodbc.connect(
            "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
            f"DBQ={copy};READONLY=TRUE",
            readonly=True,
        )
        try:
            return {name: _read_table(connection, name) for name in names}
        finally:
            connection.close()


def _read_table(connection: pyodbc.Connection, name: str) -> list[Row]:
    # Access has no SQLAlchemy dialect. The name is always a constant from this file.
    cursor = connection.execute(f"SELECT * FROM [{name}]")
    columns = [column[0].upper() for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def number(value: object) -> Decimal:
    """Access stores amounts as floats. Their shortest text is what was typed."""
    return Decimal(str(value or 0))


def plain(value: object) -> str:
    """A quantity, rate or percentage without needless zeros."""
    return f"{number(value).normalize():f}"


def rupees(value: object) -> str:
    return f"{number(value):.2f}"


def day(value: object) -> str:
    return "" if value is None else f"{value:%Y-%m-%d}"


def made_up_customer(position: int) -> Row:
    """A customer with the same fields as a real one, and nothing taken from one."""
    return {
        "customer": f"C{position:02}",
        "name": f"TEST CUSTOMER {position:02}",
        "address": f"TEST ADDRESS {position:02}",
        "phone": f"00000000{position:02}",
        "gstin": f"32TESTX{position:04}X1Z0",
        "email": f"customer{position:02}@example.com",
    }


class Customers:
    """Gives every real customer code its own made-up customer."""

    def __init__(self) -> None:
        self._codes: dict[object, str] = {}
        self.rows: list[Row] = []

    def replace(self, real: object) -> str:
        if real not in self._codes:
            self.rows.append(made_up_customer(len(self.rows) + 1))
            self._codes[real] = str(self.rows[-1]["customer"])
        return self._codes[real]


def line_amount(line: Row) -> Decimal:
    """Taxable value plus tax of a bill line, by BR-03."""
    gross = number(line["QUANTITY"]) * number(line["SRATE"])
    taxable = round_rupees(gross - percentage(gross, number(line["DISCOUNT"])))
    return taxable + sum(
        percentage(taxable, number(line[tax])) for tax in ("CGST", "SGST")
    )


def rounding(bill: Row) -> Decimal:
    """The saved whole-rupee rounding: net amount minus the exact total.

    An exact 50 paise always went up, but was often saved with a minus sign.
    """
    saved = round_rupees(number(bill["COINROUND"]))
    return abs(saved) if abs(saved) == Decimal("0.50") else saved


def pick_bills(tables: dict[str, list[Row]]) -> list[tuple[Row, list[Row]]]:
    """Choose bills that cover every case in the data, then some ordinary ones."""
    lines = defaultdict(list)
    for line in tables["BILLDETAILS"]:
        lines[line["BILLNO"]].append(line)

    bills = []
    for bill in sorted(tables["BILLMASTER"], key=lambda row: row["BILLNO"]):
        own = lines[bill["BILLNO"]]
        if not own or bill["NETAMOUNT"] is None:
            continue
        # A few bills differ by 2 paise before the rounding, because VB6 rounds
        # an exact half to the even number (D17). They are left out.
        total = sum(line_amount(line) for line in own)
        if number(bill["NETAMOUNT"]) - total == rounding(bill):
            bills.append((bill, own, total))

    def split_over_batches(own: list[Row]) -> bool:
        sold = {(line["ITEMCODE"], line["SLNO"]) for line in own if line["QUANTITY"]}
        return max(Counter(item for item, _ in sold).values(), default=0) > 1

    cases: list[tuple[int, Callable[[list[Row], Decimal], bool]]] = [
        (3, lambda own, _: any(line["FREE"] for line in own)),
        (3, lambda own, _: any(line["DISCOUNT"] for line in own)),
        (2, lambda own, _: any(line["CGST"] == 9 for line in own)),
        (1, lambda own, _: any(line["CGST"] == 6 for line in own)),
        (3, lambda own, _: split_over_batches(own)),
        (2, lambda _, total: total % 1 == Decimal("0.5")),
        (2, lambda own, _: len(own) >= 5),
    ]
    chosen: dict[object, tuple[Row, list[Row]]] = {}
    for wanted, matches in cases:
        found = [b for b in bills if matches(b[1], b[2])]
        have = sum(bill["BILLNO"] in chosen for bill, _, _ in found)
        for bill, own, _ in found:
            if have >= wanted:
                break
            if bill["BILLNO"] not in chosen:
                chosen[bill["BILLNO"]] = (bill, own)
                have += 1
    # Fill up with ordinary bills spread over the year.
    rest = [b for b in bills if b[0]["BILLNO"] not in chosen]
    missing = BILLS - len(chosen)
    for position in range(missing):
        bill, own, _ = rest[position * len(rest) // missing]
        chosen[bill["BILLNO"]] = (bill, own)
    return [chosen[key] for key in sorted(chosen)]


def pick_receipts(tables: dict[str, list[Row]]) -> list[tuple[Row, list[Row]]]:
    """Choose receipts that add up, the ones paying several bills first."""
    lines = defaultdict(list)
    for line in tables["RECEIPTENTRYDETAILS"]:
        lines[line["RNO"]].append(line)
    bill_dates = {bill["BILLNO"]: bill["DATE"] for bill in tables["BILLMASTER"]}
    good = [
        (receipt, lines[receipt["RNO"]])
        for receipt in tables["RECEIPTENTRYMASTER"]
        if number(receipt["TOTALAMOUNT"])
        == sum(number(line["BAMTRECEIVED"]) for line in lines[receipt["RNO"]])
        and not any(line["DISCOUNT"] for line in lines[receipt["RNO"]])
        and all(
            bill_dates[line["BILLNO"]] <= receipt["DATE"]
            for line in lines[receipt["RNO"]]
        )
    ]
    good.sort(key=lambda item: (-len(item[1]), item[0]["RNO"]))
    return sorted(good[:RECEIPTS], key=lambda item: item[0]["RNO"])


def pick_stock(tables: dict[str, list[Row]]) -> list[tuple[list[Row], list[Row]]]:
    """Choose products whose stock adds up and was sold oldest first (BR-01).

    Only batches with stock, or sold in this file, are looked at: the others
    were used up in an earlier year.
    """
    sales = defaultdict(list)
    for line in tables["BILLDETAILS"]:
        if line["DATE"] is not None:
            sales[line["ITEMCODE"]].append(line)
    batches = defaultdict(list)
    for batch in tables["BATCHDETAILS"]:
        sold_here = any(
            line["SLNO"] == batch["SLNO"] for line in sales[batch["ITEMCODE"]]
        )
        if batch["STOCK"] or sold_here:
            batches[batch["ITEMCODE"]].append(batch)

    good = []
    for item, own in batches.items():
        own.sort(key=lambda row: (str(row["ENTRYDATE"]), row["SLNO"]))
        sold = sorted(sales[item], key=lambda row: (row["DATE"], row["BILLNO"]))
        if len(own) > 1 and sold and _adds_up_oldest_first(own, sold):
            good.append((own, sold))
    good.sort(key=lambda pair: (-len(pair[0]), -len(pair[1]), pair[0][0]["ITEMCODE"]))
    return good[:PRODUCTS]


def _adds_up_oldest_first(batches: list[Row], sales: list[Row]) -> bool:
    if any(batch["ENTRYDATE"] is None for batch in batches):
        return False
    left = {batch["SLNO"]: number(batch["QTY"]) for batch in batches}
    for sale in sales:
        in_stock = [
            batch["SLNO"]
            for batch in batches
            if left[batch["SLNO"]] > 0 and batch["ENTRYDATE"] <= sale["DATE"]
        ]
        if not in_stock or in_stock[0] != sale["SLNO"]:
            return False
        left[sale["SLNO"]] -= number(sale["QUANTITY"]) + number(sale["FREE"])
    return all(left[batch["SLNO"]] == number(batch["STOCK"]) for batch in batches)


def build_files(current: dict[str, list[Row]], old: dict[str, list[Row]]) -> Files:
    """The rows of every CSV file, with customers and numbers replaced."""
    customers = Customers()
    files: Files = {
        name: []
        for name in (
            "customers",
            "bills",
            "bill_lines",
            "receipts",
            "receipt_lines",
            "stock_batches",
            "stock_sales",
        )
    }
    for bill_no, (bill, lines) in enumerate(pick_bills(current), 1):
        files["bills"].append(
            {
                "bill_no": bill_no,
                "date": day(bill["DATE"]),
                "customer": customers.replace(("current", bill["CUCODE"])),
                "net_amount": rupees(bill["NETAMOUNT"]),
                "rounding": rupees(rounding(bill)),
            }
        )
        for line_no, line in enumerate(lines, 1):
            files["bill_lines"].append(
                {
                    "bill_no": bill_no,
                    "line_no": line_no,
                    "product_code": line["ITEMCODE"],
                    "batch_no": line["BATCHNO"],
                    "expiry": day(line["EXPIRYDATE"]),
                    "mrp": rupees(line["MRP"]),
                    "rate": rupees(line["SRATE"]),
                    "quantity": plain(line["QUANTITY"]),
                    "free": plain(line["FREE"]),
                    "discount_percent": plain(line["DISCOUNT"]),
                    "cgst_percent": plain(line["CGST"]),
                    "sgst_percent": plain(line["SGST"]),
                }
            )

    # The date saved on a receipt line has the day and year mixed up in places.
    bill_dates = {bill["BILLNO"]: bill["DATE"] for bill in old["BILLMASTER"]}
    bill_numbers: dict[object, int] = {}
    for receipt_no, (receipt, lines) in enumerate(pick_receipts(old), 1):
        files["receipts"].append(
            {
                "receipt_no": receipt_no,
                "date": day(receipt["DATE"]),
                "customer": customers.replace(("old", receipt["CUCODE"])),
                "total": rupees(receipt["TOTALAMOUNT"]),
            }
        )
        for line in lines:
            new_number = bill_numbers.setdefault(
                line["BILLNO"], FIRST_RECEIPT_BILL_NO + len(bill_numbers)
            )
            files["receipt_lines"].append(
                {
                    "receipt_no": receipt_no,
                    "bill_no": new_number,
                    "bill_date": day(bill_dates[line["BILLNO"]]),
                    "bill_amount": rupees(line["BILLAMOUNT"]),
                    "balance_before": rupees(line["BBALANCE"]),
                    "received": rupees(line["BAMTRECEIVED"]),
                }
            )

    for batches, sales in pick_stock(current):
        refs = {}
        for batch in batches:
            refs[batch["SLNO"]] = len(files["stock_batches"]) + 1
            files["stock_batches"].append(
                {
                    "batch_ref": refs[batch["SLNO"]],
                    "product_code": batch["ITEMCODE"],
                    "batch_no": batch["BATCHNO"],
                    "entry_date": day(batch["ENTRYDATE"]),
                    "expiry": day(batch["EXPIRYDATE"]),
                    "mrp": rupees(batch["MRP"]),
                    "purchase_rate": rupees(batch["PRATE"]),
                    "sales_rate": rupees(batch["SRATE"]),
                    "ptr": rupees(batch["PP"]),
                    "received": plain(batch["QTY"]),
                    "stock": plain(batch["STOCK"]),
                }
            )
        sale_no, last_bill = 0, None
        for sale in sales:
            if sale["BILLNO"] != last_bill:
                sale_no, last_bill = sale_no + 1, sale["BILLNO"]
            files["stock_sales"].append(
                {
                    "product_code": sale["ITEMCODE"],
                    "sale_no": sale_no,
                    "date": day(sale["DATE"]),
                    "batch_ref": refs[sale["SLNO"]],
                    "quantity": plain(sale["QUANTITY"]),
                    "free": plain(sale["FREE"]),
                }
            )
    files["customers"] = customers.rows
    return files


def words(text: str) -> set[str]:
    """Words of 3 or more characters. Plain numbers need 5 digits: a shorter one
    is a quantity or a house number, and points to nobody."""
    found = re.findall(r"[A-Z0-9]{3,}", text.upper())
    return {word for word in found if len(word) >= 5 or not word.isdigit()}


def find_real_details(text: str, sources: Iterable[dict[str, list[Row]]]) -> set[str]:
    """Every real detail found in the text, whole or as a single word."""
    details = {
        str(row[column]).strip().upper()
        for tables in sources
        for table, columns in PRIVATE_COLUMNS.items()
        for row in tables[table]
        for column in columns.split()
        if row.get(column)
    }
    upper, own_words = text.upper(), words(text)
    found = {detail for detail in details if len(detail) >= 5 and detail in upper}
    for detail in details:
        found |= words(detail) & own_words
    return found


def to_csv(rows: list[Row]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Make the files in tests/golden/.")
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    bill_tables = [*PRIVATE_COLUMNS, "BILLDETAILS", "BATCHDETAILS"]
    receipt_tables = [*PRIVATE_COLUMNS, "RECEIPTENTRYMASTER", "RECEIPTENTRYDETAILS"]
    current = read_tables(options.current, bill_tables)
    old = read_tables(options.receipts, receipt_tables)

    files = build_files(current, old)
    values = [
        str(value) for rows in files.values() for row in rows for value in row.values()
    ]
    found = find_real_details("\n".join(values), [current, old])
    if found:
        logger.error("Nothing written. Real details found: %s", sorted(found))
        return 1
    for name, rows in files.items():
        path = GOLDEN_FOLDER / f"{name}.csv"
        path.write_text(to_csv(rows), encoding="utf-8", newline="\n")
        logger.info("%s: %d rows", path.name, len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
