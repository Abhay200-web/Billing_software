"""The shared unit of work: save everything or nothing."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work


def new_user(name: str) -> User:
    return User(username=name, password_hash="not-a-real-hash")


def count_users(session) -> int:
    session.rollback()  # see only what was really saved
    return session.scalar(select(func.count()).select_from(User))


def test_success_is_saved(migrated_session):
    with unit_of_work(migrated_session):
        migrated_session.add(new_user("abc"))
    assert count_users(migrated_session) == 1


def test_any_error_undoes_everything(migrated_session):
    with pytest.raises(NotAllowed), unit_of_work(migrated_session):
        migrated_session.add(new_user("abc"))
        migrated_session.flush()
        raise NotAllowed("no")
    assert count_users(migrated_session) == 0


def test_database_conflict_becomes_a_plain_message(migrated_session):
    with (
        pytest.raises(InvalidInput, match="Already used."),
        unit_of_work(migrated_session, on_conflict="Already used."),
    ):
        migrated_session.add_all([new_user("abc"), new_user("ABC")])
    assert count_users(migrated_session) == 0


def test_unexpected_database_conflict_is_not_hidden(migrated_session):
    with pytest.raises(IntegrityError), unit_of_work(migrated_session):
        migrated_session.add_all([new_user("abc"), new_user("ABC")])
    assert count_users(migrated_session) == 0
