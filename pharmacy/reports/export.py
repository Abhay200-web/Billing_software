"""Write a report table to an Excel or CSV file (WP15-B3)."""

import csv
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from pharmacy.common.errors import InvalidInput

Value = str | int | Decimal | dt.date | None


@dataclass(frozen=True)
class Table:
    headers: Sequence[str]
    rows: Sequence[Sequence[Value]]


def write_table(path: Path, table: Table) -> Path:
    """Write `.xlsx` or `.csv`, by the file's ending, replacing an old file."""
    writers = {".xlsx": _write_xlsx, ".csv": _write_csv}
    writer = writers.get(path.suffix.lower())
    if writer is None:
        raise InvalidInput("Save the report as an Excel (.xlsx) or CSV file.")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        writer(path, table)
    except OSError as error:
        raise InvalidInput(
            f"Could not write {path}. Close it if it is open in Excel."
        ) from error
    return path


def _write_xlsx(path: Path, table: Table) -> None:
    book = Workbook()
    sheet = book.active
    sheet.append(list(table.headers))
    for row in table.rows:
        sheet.append(list(row))
    for cells in sheet.iter_rows():
        for cell in cells:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # a name starting "=" is not a formula
            elif isinstance(cell.value, Decimal):
                cell.number_format = "0.00"
            elif isinstance(cell.value, dt.date):
                cell.number_format = "dd-mm-yyyy"
    for number, header in enumerate(table.headers, start=1):
        cell = sheet.cell(1, number)
        cell.font = Font(bold=True)
        longest = max(
            len(str(row[number - 1] or "")) for row in [*table.rows, table.headers]
        )
        sheet.column_dimensions[get_column_letter(number)].width = longest + 2
    sheet.freeze_panes = "A2"
    book.save(path)


def _write_csv(path: Path, table: Table) -> None:
    # The byte order mark lets Excel read names that are not plain English.
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(table.headers)
        for row in table.rows:
            writer.writerow(
                [
                    # Excel would run a text starting like this as a formula.
                    f"'{value}"
                    if isinstance(value, str) and value.startswith(("=", "+", "@"))
                    else value
                    for value in row
                ]
            )
