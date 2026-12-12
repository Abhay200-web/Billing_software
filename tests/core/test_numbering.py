"""WP02-B2: persistence, year boundaries and independent concurrent sessions."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, insert, select
from sqlalchemy.exc import IntegrityError

from pharmacy.common.errors import InvalidInput
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.settings import Counter
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.numbering import CounterName, financial_year, next_number

DAY = dt.date(2026, 12, 12)


@pytest.mark.parametrize("name", list(CounterName))
def test_each_series_starts_at_one_and_increments(migrated_session, name):
    with unit_of_work(migrated_session):
        assert next_number(migrated_session, name, DAY) == 1
        assert next_number(migrated_session, name, DAY) == 2


def test_series_are_independent(migrated_session):
    with unit_of_work(migrated_session):
        assert next_number(migrated_session, "bill", DAY) == 1
        assert next_number(migrated_session, "receipt", DAY) == 1
        assert next_number(migrated_session, "bill", DAY) == 2
        assert next_number(migrated_session, "receipt", DAY) == 2


def test_cash_and_credit_call_the_same_bill_series(migrated_session):
    with unit_of_work(migrated_session):
        cash_bill = next_number(migrated_session, CounterName.BILL, DAY)
    with unit_of_work(migrated_session):
        credit_bill = next_number(migrated_session, CounterName.BILL, DAY)
    with unit_of_work(migrated_session):
        cash_bill_again = next_number(migrated_session, CounterName.BILL, DAY)
    assert [cash_bill, credit_bill, cash_bill_again] == [1, 2, 3]


@pytest.mark.parametrize(
    ("date", "year"),
    [
        (dt.date(2026, 3, 31), 2025),
        (dt.date(2026, 4, 1), 2026),
        (dt.date(2027, 1, 1), 2026),
        (dt.date(2027, 3, 31), 2026),
        (dt.date(2027, 4, 1), 2027),
    ],
)
def test_financial_year_boundaries(date, year):
    assert financial_year(date) == year


def test_year_end_starts_new_series_without_erasing_old_counter(migrated_session):
    march = dt.date(2027, 3, 31)
    april = dt.date(2027, 4, 1)
    with unit_of_work(migrated_session):
        assert next_number(migrated_session, "bill", march) == 1
        assert next_number(migrated_session, "bill", march) == 2
        assert next_number(migrated_session, "bill", april) == 1
        assert next_number(migrated_session, "bill", march) == 3
        assert next_number(migrated_session, "bill", april) == 2


def test_number_persists_across_new_database_sessions(migrated_engine):
    sessions = make_session_factory(migrated_engine)
    with sessions.begin() as session:
        assert next_number(session, "receipt", DAY) == 1
    with sessions.begin() as session:
        assert next_number(session, "receipt", DAY) == 2


@pytest.mark.parametrize("already_exists", [False, True])
def test_failed_document_rolls_back_counter_and_document(
    migrated_engine, already_exists
):
    metadata = MetaData()
    document = Table("test_document", metadata, Column("id", Integer, primary_key=True))
    metadata.create_all(migrated_engine)
    sessions = make_session_factory(migrated_engine)
    if already_exists:
        with sessions.begin() as session:
            assert next_number(session, "receipt", DAY) == 1
    with pytest.raises(RuntimeError), sessions() as session, unit_of_work(session):
        session.execute(insert(document).values(id=1))
        assert next_number(session, "receipt", DAY) == (2 if already_exists else 1)
        raise RuntimeError("document save failed")
    with sessions.begin() as session:
        assert session.scalar(select(document.c.id)) is None
        assert next_number(session, "receipt", DAY) == (2 if already_exists else 1)


def test_first_use_helper_does_not_commit_other_pending_work(migrated_engine):
    sessions = make_session_factory(migrated_engine)
    with sessions() as session:
        assert next_number(session, "claim", DAY) == 1
        session.rollback()
    with sessions.begin() as session:
        assert session.get(Counter, ("claim", 2026)) is None
        assert next_number(session, "claim", DAY) == 1


@pytest.mark.parametrize("name", ["", "typo", "cash_bill", "credit_bill", None, True])
def test_unknown_series_is_rejected_without_creating_rows(migrated_session, name):
    with pytest.raises(InvalidInput):
        next_number(migrated_session, name, DAY)
    assert migrated_session.scalar(select(Counter.name)) is None


@pytest.mark.parametrize("date", [None, "2026-12-12", dt.datetime(2026, 12, 12)])
def test_explicit_document_date_is_required(migrated_session, date):
    with pytest.raises(InvalidInput):
        next_number(migrated_session, "bill", date)
    assert migrated_session.scalar(select(Counter.name)) is None


def test_database_rejects_duplicate_counter_key(migrated_session):
    migrated_session.add(Counter(name="bill", financial_year=2026, last_number=0))
    migrated_session.commit()
    with pytest.raises(IntegrityError), unit_of_work(migrated_session):
        migrated_session.execute(
            insert(Counter).values(name="bill", financial_year=2026, last_number=0)
        )


@pytest.mark.parametrize("warm_counter", [False, True])
def test_simultaneous_committed_numbers_are_unique(migrated_engine, warm_counter):
    sessions = make_session_factory(migrated_engine)
    if warm_counter:
        with sessions.begin() as session:
            assert next_number(session, "bill", DAY) == 1
    workers, per_worker = 8, 4
    barrier = Barrier(workers)

    def issue_numbers(worker):
        barrier.wait(timeout=15)
        issued = []
        for _ in range(per_worker):
            with sessions() as session, unit_of_work(session):
                number = next_number(session, "bill", DAY)
            issued.append(number)
        return issued

    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(issue_numbers, range(workers)))
    numbers = [number for result in results for number in result]
    start = 2 if warm_counter else 1
    assert sorted(numbers) == list(range(start, start + workers * per_worker))
    with sessions() as session:
        assert session.get(Counter, ("bill", 2026)).last_number == max(numbers)
