"""Typed settings and defaults (WP02-B1, FR-SET-01).

The database location is read-only here: it comes from the open database.
Choose and remember a new location through pharmacy.config before opening it.
"""

from collections.abc import Mapping
from pathlib import Path

from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.common.money import round_rupees
from pharmacy.db.engine import suggest_data_folder
from pharmacy.db.models.security import User
from pharmacy.db.models.settings import Setting
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.security import activity

SettingValue = str | int | bool | Path | None

_TEXT_DEFAULTS = {
    "shop_name": "",
    "address_line_1": "",
    "address_line_2": "",
    "address_line_3": "",
    "gstin": "",
    "state_code": "",
    "phone_1": "",
    "phone_2": "",
    "drug_licence_1": "",
    "drug_licence_2": "",
    "bank_name": "",
    "bank_account_number": "",
    "ifsc": "",
    "printer_mode": "A4",
    "smtp_host": "smtp.gmail.com",
    "smtp_user": "",
    # The COM port of the SMS modem, for example COM3 (WP15-B1). Empty: none.
    "sms_port": "",
    # Ledger codes for the accounts transfer (WP13-B1). The numbers are the ones
    # the old program used. The tax accounts have no old number: set them.
    "ledger_cash": "1110001",
    "ledger_bank": "1111007",
    "ledger_sales": "1304001",
    "ledger_purchase": "1302000",
    "ledger_rounding": "1407001",
    "ledger_supplier_prefix": "1109",
    "ledger_cgst_paid": "",
    "ledger_sgst_paid": "",
    "ledger_igst_paid": "",
    # Cash in hand before the first document in this system (WP13-B2 day book).
    "cash_opening_balance": "0.00",
}
_INT_DEFAULTS = {
    "expiry_warning_days": 90,
    "urgent_expiry_days": 30,
    "drive_backup_retention": 12,
    "smtp_port": 587,
    "sms_baud": 9600,
    # The supplier company whose daily file goes to Viva (WP13-B5). 0: none.
    "viva_company_id": 0,
}
_BOOL_DEFAULTS = {
    "cess_flag": False,
    # Text the customer when a receipt is saved (FR-INT-01).
    "sms_receipts": False,
}
_PATH_KEYS = {
    "data_folder",
    "backup_folder",
    "export_folder",
    "orderpro_folder",
    "viva_folder",
    "logo_path",
}


def _default(session: Session, key: str) -> SettingValue:
    if key in _TEXT_DEFAULTS:
        return _TEXT_DEFAULTS[key]
    if key in _INT_DEFAULTS:
        return _INT_DEFAULTS[key]
    if key in _BOOL_DEFAULTS:
        return _BOOL_DEFAULTS[key]
    if key in _PATH_KEYS:
        url = session.get_bind().engine.url
        database = url.database
        folder = (
            Path(database).resolve().parent
            if url.get_backend_name() == "sqlite"
            and database
            and database != ":memory:"
            else suggest_data_folder()
        )
        return {
            "data_folder": folder,
            "backup_folder": folder / "backups",
            "export_folder": folder / "exports",
            # Point this at the handheld app's Dropbox folder.
            "orderpro_folder": folder / "exports" / "orderpro",
            "viva_folder": folder / "exports" / "viva",
            "logo_path": None,
        }[key]
    raise InvalidInput(f"Unknown setting: {key}.")


def _ledger_code(key: str, value: str) -> str:
    code = value.strip()
    if len(code) > 12 or not code.isalnum() and code:
        raise InvalidInput(f"{key} must be letters and digits only, up to 12.")
    return code


def _cash_balance(value: str) -> str:
    """Rupees as text, to two decimals; it can be less than zero."""
    return str(round_rupees(value.strip()))


def _printer_mode(value: str) -> str:
    mode = value.strip().upper()
    if mode != "A4":
        raise InvalidInput("Only A4 printing is supported.")
    return mode


def _decode(key: str, value: str) -> SettingValue:
    if key == "printer_mode":
        return _printer_mode(value)
    if key.startswith("ledger_"):
        return _ledger_code(key, value)
    if key == "cash_opening_balance":
        return _cash_balance(value)
    if key in _TEXT_DEFAULTS:
        return value
    if key in _INT_DEFAULTS:
        try:
            number = int(value)
        except ValueError as error:
            raise InvalidInput(f"{key} must be a whole number.") from error
        if (
            number < 0
            or (key == "drive_backup_retention" and number == 0)
            or (key == "smtp_port" and not 1 <= number <= 65535)
            or (key == "sms_baud" and number == 0)
        ):
            raise InvalidInput(f"{key} is outside its allowed range.")
        return number
    if key in _BOOL_DEFAULTS:
        if value not in {"true", "false"}:
            raise InvalidInput(f"{key} must be true or false.")
        return value == "true"
    if key in _PATH_KEYS:
        if key == "logo_path" and not value:
            return None
        path = Path(value)
        if not value or not path.is_absolute():
            raise InvalidInput(f"{key} must be a full path.")
        return path
    raise InvalidInput(f"Unknown setting: {key}.")


def get_setting(session: Session, key: str) -> SettingValue:
    default = _default(session, key)
    if key == "data_folder":
        return default
    setting = session.get(Setting, key)
    return default if setting is None else _decode(key, setting.value)


def get_text(session: Session, key: str) -> str:
    value = get_setting(session, key)
    if not isinstance(value, str):
        raise InvalidInput(f"{key} is not a text setting.")
    return value


def get_int(session: Session, key: str) -> int:
    value = get_setting(session, key)
    if type(value) is not int:
        raise InvalidInput(f"{key} is not an integer setting.")
    return value


def get_bool(session: Session, key: str) -> bool:
    value = get_setting(session, key)
    if not isinstance(value, bool):
        raise InvalidInput(f"{key} is not a boolean setting.")
    return value


def get_path(session: Session, key: str) -> Path | None:
    value = get_setting(session, key)
    if value is not None and not isinstance(value, Path):
        raise InvalidInput(f"{key} is not a path setting.")
    return value


def _encode(key: str, value: SettingValue) -> str:
    if key in _TEXT_DEFAULTS and isinstance(value, str):
        if key == "printer_mode":
            return _printer_mode(value)
        if key.startswith("ledger_"):
            return _ledger_code(key, value)
        if key == "cash_opening_balance":
            return _cash_balance(value)
        return value.strip()
    if key in _INT_DEFAULTS and type(value) is int:
        return str(_decode(key, str(value)))
    if key in _BOOL_DEFAULTS and isinstance(value, bool):
        return "true" if value else "false"
    if key in _PATH_KEYS and isinstance(value, (str, Path)):
        raw = str(value)
        _decode(key, raw)
        return raw
    if key == "logo_path" and value is None:
        return ""
    raise InvalidInput(f"The value for {key} has the wrong type.")


def _check_expiry_days(session: Session, encoded: dict[str, str]) -> None:
    keys = ("urgent_expiry_days", "expiry_warning_days")
    if not encoded.keys() & set(keys):
        return
    urgent, short = (
        int(encoded[key]) if key in encoded else get_int(session, key) for key in keys
    )
    if urgent > short:
        raise InvalidInput(
            "The urgent expiry days cannot be more than the short expiry days."
        )


def update_settings(
    session: Session, user: User, values: Mapping[str, SettingValue]
) -> None:
    """Save settings and their activity entry together, or roll everything back."""
    with unit_of_work(session):
        encoded = {}
        for key, value in values.items():
            _default(session, key)
            if key == "data_folder":
                raise InvalidInput(
                    "Choose the data location before opening the database."
                )
            encoded[key] = _encode(key, value)
        _check_expiry_days(session, encoded)
        for key, raw in encoded.items():
            row = session.get(Setting, key)
            if row is None:
                session.add(Setting(key=key, value=raw))
            else:
                row.value = raw
        if encoded:
            activity.log(
                session,
                user,
                "settings",
                "Update settings",
                ", ".join(sorted(encoded))[:255],
            )
