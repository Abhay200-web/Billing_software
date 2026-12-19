"""Reports of returns to companies and damage entries (WP10-B2)."""

import datetime as dt
from decimal import Decimal

from sqlalchemy.orm import Session

from pharmacy.reports.export import Table
from pharmacy.services.claims.company_returns import search_returns
from pharmacy.services.claims.damage import search_damage

ZERO = Decimal("0.00")


def company_return_table(
    session: Session,
    date_from: dt.date,
    date_to: dt.date,
    *,
    company_id: int | None = None,
) -> Table:
    """Returns by date and company, without cancelled ones, with a grand total."""
    rows, grand = [], ZERO
    for saved in search_returns(
        session, company_id=company_id, start=date_from, end=date_to
    ):
        for line in saved.lines:
            rows.append(
                (
                    saved.return_date,
                    f"{saved.financial_year}/{saved.number}",
                    saved.company_name,
                    line.product_name,
                    line.batch_no,
                    line.quantity,
                    line.free_quantity,
                    line.rate,
                    line.total,
                )
            )
        grand += saved.total
    rows.append(("Total", "", "", "", "", "", "", "", grand))
    return Table(
        (
            "Date",
            "Return",
            "Company",
            "Product",
            "Batch",
            "Quantity",
            "Free",
            "Rate",
            "Amount",
        ),
        rows,
    )


def damage_table(session: Session, date_from: dt.date, date_to: dt.date) -> Table:
    """Damage entries by date, without cancelled ones. Quantity and rate only."""
    rows = []
    for saved in search_damage(session, start=date_from, end=date_to):
        for line in saved.lines:
            rows.append(
                (
                    saved.entry_date,
                    f"{saved.financial_year}/{saved.number}",
                    line.product_name,
                    line.batch_no,
                    line.quantity,
                    line.rate,
                )
            )
    return Table(("Date", "Entry", "Product", "Batch", "Quantity", "Rate"), rows)
