"""Prepare a separate database for the next financial year (WP14-B3, FR-CLS-03)."""

import datetime as dt
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.util import CommandError
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.common.money import round_rupees
from pharmacy.db.backup import (
    check_integrity,
    database_path,
    file_engine,
    migration_config,
)
from pharmacy.db.base import Base
from pharmacy.db.engine import DATABASE_FILE_NAME, make_session_factory
from pharmacy.db.models.masters import Product, Tax
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Setting
from pharmacy.db.models.stock import Batch, StockMovement
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.reports.daybook import daybook
from pharmacy.services.backup.local import require_clean_session
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator
from pharmacy.services.stock.posting import Movement, Reason, post
from pharmacy.services.stock.verification import check_stock

logger = logging.getLogger(__name__)

_YEAR_START = "closing.financial_year_start"
_BILL_DATE = "closing.bill_date"
_MONTHLY_CLOSE_DATE = "closing.monthly_close_date"
_CASH_OPENING = "cash_opening_balance"
_CARRIED_TABLES = {
    "accounts",
    "batches",
    "categories",
    "companies",
    "contents",
    "customers",
    "divisions",
    "doctors",
    "free_offers",
    "products",
    "routes",
    "salesmen",
    "settings",
    "stores",
    "suppliers",
    "taxes",
    "user_access",
    "users",
}


@dataclass(frozen=True)
class YearEndResult:
    previous_database: Path
    new_database: Path
    opens_on: dt.date


def close_financial_year(
    session: Session, user: User, closes_on: dt.date, new_data_folder: Path
) -> YearEndResult:
    """Prepare the next year's file. Existing sessions still use the old year."""
    if (
        type(closes_on) is not dt.date
        or (closes_on.month, closes_on.day) != (3, 31)
        or not 1 < closes_on.year < 9999
    ):
        raise InvalidInput("Choose 31 March of the financial year you are closing.")
    opens_on = closes_on + dt.timedelta(days=1)
    require_clean_session(session)

    target = Path(new_data_folder).resolve()
    try:
        previous = database_path(session.get_bind().engine)
        if target.exists():
            raise NotAllowed("Choose a new folder for the next financial year.")
        with TemporaryDirectory(prefix=".year-end-", dir=target.parent) as work:
            candidate = Path(work) / DATABASE_FILE_NAME
            with unit_of_work(session):
                session.expire_all()
                actor = require_administrator(session, user)
                # Take the SQLite write lock before reading stock and masters.
                # Other sessions cannot post while the opening data are copied.
                session.execute(
                    update(Setting)
                    .where(Setting.key == _YEAR_START)
                    .values(value=Setting.value)
                )
                _check_cutoff(session, closes_on)
                _prepare_new_database(session, actor.id, candidate, closes_on, opens_on)

            # Reserve a previously unused destination. The complete database is
            # published with a rename on the same volume.
            target.mkdir()
            published = target / DATABASE_FILE_NAME
            try:
                candidate.rename(published)
            except OSError:
                target.rmdir()
                raise
    except ValueError as error:
        raise InvalidInput(str(error)) from error
    except (CommandError, OSError, sqlite3.Error, SQLAlchemyError) as error:
        logger.exception("Year-end database preparation failed")
        raise InvalidInput(
            "Could not prepare the new financial year. Check the folder, "
            "available disk space and other open sessions."
        ) from error
    return YearEndResult(previous, published, opens_on)


def _check_cutoff(session: Session, closes_on: dt.date) -> None:
    year_start = session.scalar(select(Setting.value).where(Setting.key == _YEAR_START))
    if year_start is not None and (
        closes_on.year != dt.date.fromisoformat(year_start).year + 1
    ):
        raise NotAllowed("Choose the end date of the financial year in this database.")
    if (
        session.scalar(
            select(StockMovement.id).where(StockMovement.moved_on > closes_on).limit(1)
        )
        is not None
    ):
        raise NotAllowed("Stock has already been posted after the closing date.")
    if check_stock(session):
        raise NotAllowed(
            "Resolve stock verification differences before closing the year."
        )


def _prepare_new_database(
    source: Session,
    actor_id: int,
    candidate: Path,
    closes_on: dt.date,
    opens_on: dt.date,
) -> None:
    cash_in_hand = str(round_rupees(daybook(source, opens_on).opening))
    command.upgrade(migration_config(candidate), "head")
    engine = file_engine(candidate)
    try:
        with make_session_factory(engine)() as destination:
            with unit_of_work(destination):
                # The migration seeds example tax codes. Use the shop's own
                # codes and IDs when copying the master data.
                destination.execute(Tax.__table__.delete())
                quantities = _copy_continuing_data(source, destination)
                destination.add_all(
                    [
                        Setting(key=_YEAR_START, value=opens_on.isoformat()),
                        Setting(key=_BILL_DATE, value=opens_on.isoformat()),
                        # The cash in hand at the end of the old year, so the new
                        # year's day book does not start from zero.
                        Setting(key=_CASH_OPENING, value=cash_in_hand),
                    ]
                )
                batches = destination.scalars(select(Batch))
                # Date the opening movement at the closing boundary so stock
                # reports already show it as opening stock on 1 April.
                post(
                    destination,
                    (Movement(batch, quantities[batch.id]) for batch in batches),
                    Reason.OPENING_STOCK,
                    f"Opening {opens_on.year}",
                    closes_on,
                )
                activity.log(
                    destination,
                    destination.get(User, actor_id),
                    "sales_closing",
                    "Open financial year",
                    opens_on.isoformat(),
                )
            check_integrity(destination.connection().connection.driver_connection)
    finally:
        engine.dispose()


def _copy_continuing_data(source: Session, destination: Session) -> dict[int, int]:
    """Carry masters and batch identities under Q10. Transactions stay in the old file."""
    quantities = {}
    # Keep foreign keys enabled by copying parents before children.
    for table in Base.metadata.sorted_tables:
        if table.name not in _CARRIED_TABLES:
            continue
        query = select(table)
        if table is Setting.__table__:
            query = query.where(
                (~Setting.key.startswith("closing.") & (Setting.key != _CASH_OPENING))
                | (Setting.key == _MONTHLY_CLOSE_DATE)
            )
        if table is Batch.__table__:
            query = query.where(Batch.stock > 0)
        for page in source.execute(query).mappings().partitions(500):
            rows = [dict(row) for row in page]
            if table is Product.__table__:
                for row in rows:
                    # Q10 default: retain the existing historical snapshots.
                    # The new opening stock is the old year's closing stock.
                    row["opening_stock"] = row["stock"]
                    row["stock"] = 0
            elif table is Batch.__table__:
                for row in rows:
                    quantities[row["id"]] = row["stock"]
                    row["stock"] = 0
            destination.execute(table.insert(), rows)
    return quantities
