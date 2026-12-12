"""Check the data folder before the database is opened (D8, D18).

create_db_engine() makes a missing folder and an empty billing.db. If the shop's
folder was moved or renamed, that would look as if every record had been lost.
So the app asks this first, and opens the database only when it is safe.
"""

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from pharmacy.config import load_data_folder
from pharmacy.db.engine import DATA_FOLDER_ENV, DATABASE_FILE_NAME


class DataState(Enum):
    FIRST_RUN = "first run"  # no folder chosen yet: ask for one
    READY = "ready"  # open the database
    MISSING = "missing"  # chosen, but the records are not there: create nothing


@dataclass(frozen=True)
class DataLocation:
    state: DataState
    folder: Path | None  # None only on a first run


def check_data_location() -> DataLocation:
    """Say what to do before opening the database. Creates nothing.

    The developers' BILLING_DATA_DIR override is always ready. A damaged
    config.json raises InvalidInput, as load_data_folder() does.
    """
    override = os.environ.get(DATA_FOLDER_ENV)
    if override:
        return DataLocation(DataState.READY, Path(override))
    folder = load_data_folder()
    if folder is None:
        return DataLocation(DataState.FIRST_RUN, None)
    found = (folder / DATABASE_FILE_NAME).is_file()
    return DataLocation(DataState.READY if found else DataState.MISSING, folder)
