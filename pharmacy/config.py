"""Remember the chosen data folder before opening the database (WP02-B1)."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from pharmacy.common.errors import InvalidInput


def config_path() -> Path:
    """The per-user configuration file; resolving it never creates files."""
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return root / "Billing Software" / "config.json"


def load_data_folder() -> Path | None:
    """Return the saved folder, or None on first run. Never hide a damaged file."""
    try:
        content = json.loads(config_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise InvalidInput(
            "Cannot read the saved data location. Check config.json."
        ) from error
    if not isinstance(content, dict):
        raise InvalidInput("The saved data location is not valid. Check config.json.")
    folder = content.get("data_folder")
    if (
        not isinstance(folder, str)
        or not folder.strip()
        or not Path(folder).is_absolute()
    ):
        raise InvalidInput("The saved data location must be a full folder path.")
    return Path(folder)


def save_data_folder(folder: Path) -> None:
    """Remember a full folder path atomically. Does not move or create a database.

    A folder chooser calls this before the database is opened. Changing this
    file does not relocate an already-open database; reopen the app afterwards.
    """
    folder = Path(folder)
    if not folder.is_absolute():
        raise InvalidInput("Choose a full data folder path.")
    target = config_path()
    temporary = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False
        ) as output:
            temporary = Path(output.name)
            json.dump({"data_folder": str(folder)}, output, indent=2)
            output.write("\n")
        temporary.replace(target)
    except OSError as error:
        raise InvalidInput(
            "Cannot save the data location. Check folder permissions."
        ) from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
