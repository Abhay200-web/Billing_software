"""WP14-B1: closing a billing date and backing up the committed result."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import event, select

from pharmacy.common.errors import InvalidInput, NotAllowed
from pharmacy.db.backup import file_engine
from pharmacy.db.engine import make_session_factory
from pharmacy.db.models.billing import Bill, BillEditAudit
from pharmacy.db.models.security import User
from pharmacy.services import settings
from pharmacy.services.backup import local
from pharmacy.services.billing.bills import BillRequest, SaleItem, edit_bill, save_bill
from pharmacy.services.closing import daily
from tests.core.billing.conftest import TODAY

YESTERDAY = TODAY - dt.timedelta(days=1)
TOMORROW = TODAY + dt.timedelta(days=1)


def test_change_to_system_date_is_saved(
    migrated_session, migrated_engine, user, logged
):
    assert daily.current_billing_date(migrated_session, today=YESTERDAY) == YESTERDAY
    assert (
        daily.change_billing_date_to_today(migrated_session, user, today=TODAY) == TODAY
    )
    assert logged()[-1][2:] == ("Change billing date", TODAY.isoformat())
    with make_session_factory(migrated_engine)() as reopened:
        assert daily.current_billing_date(reopened, today=TOMORROW) == TODAY


def test_close_only_the_displayed_billing_date(migrated_session, user, tmp_path):
    folder = tmp_path / "backups"
    settings.update_settings(migrated_session, user, {"backup_folder": folder})
    daily.change_billing_date_to_today(migrated_session, user, today=TODAY)

    with pytest.raises(InvalidInput, match="billing date changed"):
        daily.close_sales_day(migrated_session, user, YESTERDAY, today=TODAY)

    assert not daily.is_day_closed(migrated_session, YESTERDAY)
    assert not daily.is_day_closed(migrated_session, TODAY)
    assert not folder.exists()


def test_close_creates_one_backup_with_bills_and_closure(
    migrated_session, user, add, save, logged, tmp_path
):
    folder = tmp_path / "backups"
    settings.update_settings(migrated_session, user, {"backup_folder": folder})
    add("A", 10)
    bill = save(2)

    path = daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)

    assert path.parent == folder and path.is_file()
    assert logged()[-2][2:] == ("Close daily sales", TODAY.isoformat())
    assert logged()[-1][2:] == ("Create local backup", path.name)
    backup_engine = file_engine(path)
    try:
        with make_session_factory(backup_engine)() as snapshot:
            assert daily.is_day_closed(snapshot, TODAY)
            assert daily.current_billing_date(snapshot, today=TOMORROW) == TODAY
            assert snapshot.get(Bill, bill.id).net == bill.net
    finally:
        backup_engine.dispose()

    with pytest.raises(NotAllowed, match="already closed"):
        daily.close_sales_day(migrated_session, user, TODAY, today=TOMORROW)
    assert list(folder.glob("*.db")) == [path]


@pytest.mark.parametrize("is_cash", [True, False])
def test_closed_date_rejects_bill_without_consuming_number_or_stock(
    migrated_session, user, add, save, hospital, logged, is_cash
):
    batch = add("A", 10)
    daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)
    before = logged()

    with pytest.raises(NotAllowed, match="closed"):
        save(is_cash=is_cash, customer_id=hospital.id, confirmed=True)

    assert migrated_session.scalar(select(Bill.id)) is None
    assert batch.stock == 10
    assert logged() == before
    assert (
        daily.change_billing_date_to_today(migrated_session, user, today=TOMORROW)
        == TOMORROW
    )
    assert daily.is_day_closed(migrated_session, TODAY)
    assert save(bill_date=TOMORROW).number == 1


def test_bill_cannot_be_moved_into_a_closed_day(
    migrated_session, user, product, add, save
):
    batch = add("A", 10)
    bill = save(bill_date=YESTERDAY)
    daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)
    request = BillRequest(TODAY, True, [SaleItem(product.id, 2)])

    with pytest.raises(NotAllowed, match="closed"):
        edit_bill(migrated_session, user, bill.id, request, today=TODAY)

    assert bill.bill_date == YESTERDAY
    assert batch.stock == 9
    assert migrated_session.scalar(select(BillEditAudit.id)) is None


def test_bill_waiting_on_the_closing_transaction_sees_the_committed_closure(
    migrated_engine, migrated_session, user, product, add
):
    add("A", 10)
    sessions = make_session_factory(migrated_engine)
    user_id = user.id
    request = BillRequest(TODAY, True, [SaleItem(product.id, 1)])
    closing_has_lock = Event()
    bill_reserving_number = Event()

    def close():
        with sessions() as session:
            actor = session.get(User, user_id)

            def before_commit(_session):
                closing_has_lock.set()
                assert bill_reserving_number.wait(timeout=5)

            event.listen(session, "before_commit", before_commit, once=True)
            return daily.close_sales_day(session, actor, TODAY, today=TODAY)

    def bill():
        with sessions() as session:
            actor = session.get(User, user_id)

            def before_execute(_conn, statement, *_args):
                if (
                    getattr(statement, "is_update", False)
                    and statement.table.name == "counters"
                ):
                    bill_reserving_number.set()

            event.listen(session.connection(), "before_execute", before_execute)
            return save_bill(session, actor, request, today=TODAY)

    with ThreadPoolExecutor(max_workers=2) as pool:
        closure = pool.submit(close)
        assert closing_has_lock.wait(timeout=5)
        sale = pool.submit(bill)
        with pytest.raises(NotAllowed, match="closed"):
            sale.result(timeout=10)
        assert closure.result(timeout=10).is_file()

    assert migrated_session.scalar(select(Bill.id)) is None


def test_backup_failure_leaves_date_closed_and_backup_can_be_retried(
    migrated_session, user, add, save, tmp_path
):
    blocked = tmp_path / "a-file"
    blocked.touch()
    settings.update_settings(migrated_session, user, {"backup_folder": blocked})
    add("A", 10)

    with pytest.raises(InvalidInput, match="are closed, but the local backup failed"):
        daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)

    with pytest.raises(NotAllowed, match="closed"):
        save()
    folder = tmp_path / "backups"
    settings.update_settings(migrated_session, user, {"backup_folder": folder})
    assert local.create_local_backup(migrated_session, user).is_file()


@pytest.fixture
def administrator(migrated_session):
    row = User(username="boss", password_hash="x", is_administrator=True)
    migrated_session.add(row)
    migrated_session.commit()
    return row


def test_administrator_reopens_a_closed_day_and_bills_can_be_saved_again(
    migrated_session, user, administrator, add, save, logged, tmp_path
):
    settings.update_settings(migrated_session, user, {"backup_folder": tmp_path})
    add("A", 10)
    daily.change_billing_date_to_today(migrated_session, user, today=TODAY)
    daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)
    with pytest.raises(NotAllowed, match="closed"):
        save(1)

    daily.reopen_sales_day(migrated_session, administrator, TODAY)

    assert not daily.is_day_closed(migrated_session, TODAY)
    assert save(1).bill_date == TODAY
    assert logged()[-2][2:] == ("Reopen daily sales", TODAY.isoformat())
    assert logged()[-2][0] == "boss"
    # The day can be closed again after a reopen.
    daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)
    assert daily.is_day_closed(migrated_session, TODAY)


def test_reopen_needs_an_available_administrator_and_changes_nothing_otherwise(
    migrated_session, user, administrator, tmp_path
):
    settings.update_settings(migrated_session, user, {"backup_folder": tmp_path})
    daily.change_billing_date_to_today(migrated_session, user, today=TODAY)
    daily.close_sales_day(migrated_session, user, TODAY, today=TODAY)
    with pytest.raises(NotAllowed):
        daily.reopen_sales_day(migrated_session, user, TODAY)  # not an administrator
    assert daily.is_day_closed(migrated_session, TODAY)
    administrator.is_active = False
    migrated_session.commit()
    with pytest.raises(NotAllowed):
        daily.reopen_sales_day(migrated_session, administrator, TODAY)
    assert daily.is_day_closed(migrated_session, TODAY)


def test_reopen_refuses_a_day_that_is_not_closed_and_a_bad_date(
    migrated_session, administrator, logged
):
    with pytest.raises(NotAllowed, match="not closed"):
        daily.reopen_sales_day(migrated_session, administrator, TODAY)
    with pytest.raises(InvalidInput, match="date to reopen"):
        daily.reopen_sales_day(migrated_session, administrator, "2026-12-12")  # type: ignore[arg-type]
    assert [row for row in logged() if row[2] == "Reopen daily sales"] == []


def test_reopening_one_day_leaves_other_closed_days_closed(
    migrated_session, user, administrator, tmp_path
):
    settings.update_settings(migrated_session, user, {"backup_folder": tmp_path})
    for day in (YESTERDAY, TODAY):
        daily.change_billing_date_to_today(migrated_session, user, today=day)
        daily.close_sales_day(migrated_session, user, day, today=day)
    daily.reopen_sales_day(migrated_session, administrator, YESTERDAY)
    assert not daily.is_day_closed(migrated_session, YESTERDAY)
    assert daily.is_day_closed(migrated_session, TODAY)
