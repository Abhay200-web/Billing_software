"""The daily file for Viva (WP13-B5, FR-ACC-05; legacy FrmViva).

For one supplier company chosen in Settings, one line for each product: what was
bought and sold that day, and the stock at the end of it. The old program kept
the day's totals in two product columns it reset on every run; here they are
worked out from the stock history, so nothing is stored or reset.
Layout as before: the date, then `code|name|bought|sold|stock`, each field
cut or padded to 7, 30, 6, 6 and 6 characters, in a file named DDMMYYYY.TXT.
"""

import datetime as dt
from pathlib import Path

from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.reports.uploads import stock_register
from pharmacy.services.settings import get_int, get_path

WIDTHS = (7, 30, 6, 6, 6)


def viva_lines(session: Session, day: dt.date) -> list[tuple[str, str, int, int, int]]:
    """(code, name, bought, sold, stock) for the company's products.

    Sold is net of sales returns. Free pieces are not counted, as before.
    """
    company_id = get_int(session, "viva_company_id")
    if not company_id:
        raise InvalidInput("Choose the Viva company in Settings first.")
    table = stock_register(session, day, day, company_id)
    column = {name: number for number, name in enumerate(table.headers)}
    return [
        (
            row[column["Code"]],
            row[column["Product"]],
            row[column["Purchase"]],
            row[column["Sales"]] - row[column["Sales return"]],
            row[column["Closing"]],
        )
        for row in table.rows
    ]


def write_viva_file(session: Session, day: dt.date) -> Path:
    """Write `<Viva folder>/DDMMYYYY.TXT`, replacing the day's earlier file."""
    lines = viva_lines(session, day)
    folder = get_path(session, "viva_folder")
    text = [f"{day:%d/%m/%Y}"]
    for line in lines:
        fields = (str(value)[:width].ljust(width) for value, width in zip(line, WIDTHS))
        text.append("|".join(fields))
    path = folder / f"{day:%d%m%Y}.TXT"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "\r\n".join(text) + "\r\n",
            encoding="cp1252",
            errors="replace",
            newline="",
        )
    except OSError as error:
        raise InvalidInput(f"Could not write {path}.") from error
    return path
