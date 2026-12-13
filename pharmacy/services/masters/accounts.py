"""Banks and ledger accounts, one list for both (WP04-B2; FR-MST-14, 15).

Receipts and supplier payments pick from this list. Neither the code nor the
name can be repeated.
"""

from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Account
from pharmacy.db.models.security import User
from pharmacy.services.masters._code_name import CodeNameMaster

_MASTER = CodeNameMaster(
    Account, "bank or account", "accounts", 8, 50, 99_999_999, unique_name=True
)


def next_account_code(session: Session) -> str:
    return _MASTER.next_code(session)


def create_account(session: Session, user: User, code: str, name: str) -> Account:
    return _MASTER.create(session, user, code, name)


def update_account(session: Session, user: User, account_id: int, name: str) -> Account:
    return _MASTER.update(session, user, account_id, name)


def delete_account(session: Session, user: User, account_id: int) -> None:
    _MASTER.delete(session, user, account_id)


def search_accounts(session: Session, text: str = "") -> list[Account]:
    return _MASTER.search(session, text)
