"""SQLite database compaction and integrity checks (WP14-B3, FR-SYS-01)."""

import logging
import sqlite3

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.backup import check_integrity, database_path
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.backup.local import require_clean_session
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator

logger = logging.getLogger(__name__)


def compact_database(session: Session, user: User) -> None:
    """Verify, compact, and verify again before reporting success."""
    require_clean_session(session)
    with unit_of_work(session):
        actor = require_administrator(session, user)
        try:
            path = database_path(session.get_bind().engine)
            connection = session.connection().connection.driver_connection
            check_integrity(connection)
            # SQLite requires VACUUM outside a physical write transaction.
            connection.execute("VACUUM").close()
            check_integrity(connection)
        except ValueError as error:
            raise InvalidInput(str(error)) from error
        except (sqlite3.Error, SQLAlchemyError) as error:
            logger.exception("Database compaction failed")
            raise InvalidInput(
                "Could not compact or verify the database. Check disk space and close "
                "other sessions before trying again."
            ) from error
        activity.log(
            session, actor, "database_maintenance", "Compact database", path.name
        )
