"""WP04-B3: customer-name corrections preserve financial and stock history."""

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, NotFound
from pharmacy.db.models.billing import Bill, BillEditAudit
from pharmacy.db.models.masters import Customer
from pharmacy.db.models.stock import StockMovement
from pharmacy.services.billing.bills import cancel_bill
from pharmacy.services.masters import customer_change, customers, routes
from pharmacy.services.stock.verification import check_stock


def columns(row):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns}


@pytest.mark.parametrize("is_cash", [False, True])
def test_rename_preserves_bill_customer_lines_stock_and_adds_audit(
    migrated_session, migrated_engine, user, add, save, hospital, logged, is_cash
):
    add("BATCH", 10)
    bill = save(is_cash=is_cash, customer_id=hospital.id)
    bill_id, customer_id = bill.id, hospital.id
    before = columns(bill)
    lines = [columns(line) for line in bill.lines]
    customer_before = columns(hospital)
    movements = [
        columns(row) for row in migrated_session.scalars(select(StockMovement))
    ]
    customer_change.rename_customer_on_bill(
        migrated_session, user, bill_id, " corrected name "
    )
    with Session(migrated_engine) as reader:
        saved = reader.get(Bill, bill_id)
        assert columns(saved) == {**before, "customer_name": "CORRECTED NAME"}
        assert [columns(line) for line in saved.lines] == lines
        assert columns(reader.get(Customer, customer_id)) == customer_before
        assert [
            columns(row) for row in reader.scalars(select(StockMovement))
        ] == movements
        audit = reader.scalars(
            select(BillEditAudit).where(BillEditAudit.bill_id == bill_id)
        ).one()
        for column in BillEditAudit.__table__.columns:
            key = column.key
            if key in before and key != "id":
                assert getattr(audit, key) == before[key]
        assert audit.changed_by_id == user.id
        assert len(audit.lines) == len(lines)
        for audit_line, line in zip(audit.lines, lines):
            for key, value in line.items():
                if key not in ("id", "bill_id"):
                    assert getattr(audit_line, key) == value
        assert check_stock(reader) == []
    assert logged()[-1][1:3] == ("customer_change", "Rename customer on bill")


@pytest.mark.parametrize("new_name", ["", " ", "X" * 51])
def test_invalid_name_creates_no_changes(
    migrated_session, user, add, save, logged, new_name
):
    add("BATCH", 10)
    bill = save()
    before, before_log = columns(bill), logged()
    with pytest.raises(InvalidInput):
        customer_change.rename_customer_on_bill(
            migrated_session, user, bill.id, new_name
        )
    assert columns(bill) == before
    assert list(migrated_session.scalars(select(BillEditAudit))) == []
    assert logged() == before_log


def test_missing_bill(migrated_session, user):
    with pytest.raises(NotFound):
        customer_change.rename_customer_on_bill(migrated_session, user, 999, "Name")


def test_cancelled_bill_cannot_be_renamed(migrated_session, user, add, save):
    add("BATCH", 10)
    bill = save()
    cancel_bill(migrated_session, user, bill.id)
    with pytest.raises(NotAllowed, match="cancelled"):
        customer_change.rename_customer_on_bill(
            migrated_session, user, bill.id, "Changed"
        )
    assert list(migrated_session.scalars(select(BillEditAudit))) == []


def test_paid_credit_bill_cannot_be_renamed(
    migrated_session, user, add, save, hospital
):
    from pharmacy.services.receipts.receipts import ReceiptRequest, save_receipt

    add("BATCH", 10)
    bill = save(is_cash=False, customer_id=hospital.id)
    save_receipt(
        migrated_session,
        user,
        ReceiptRequest(bill.bill_date, hospital.id, Decimal("1.00")),
    )
    with pytest.raises(NotAllowed, match="Money has been received"):
        customer_change.rename_customer_on_bill(
            migrated_session, user, bill.id, "Changed"
        )
    assert list(migrated_session.scalars(select(BillEditAudit))) == []


def test_logging_failure_rolls_back_name_and_audit(
    migrated_session, migrated_engine, user, add, save, monkeypatch
):
    add("BATCH", 10)
    bill = save()
    bill_id, before_name = bill.id, bill.customer_name

    def fail(*args, **kwargs):
        raise RuntimeError("log failed")

    monkeypatch.setattr(customer_change.activity, "log", fail)
    with pytest.raises(RuntimeError):
        customer_change.rename_customer_on_bill(
            migrated_session, user, bill_id, "Changed"
        )
    with Session(migrated_engine) as reader:
        assert reader.get(Bill, bill_id).customer_name == before_name
        assert list(reader.scalars(select(BillEditAudit))) == []


def test_move_does_not_change_saved_bill_or_audit(
    migrated_session, user, add, save, hospital
):
    source = routes.create_route(migrated_session, user, "1", "South")
    target = routes.create_route(migrated_session, user, "2", "North")
    customers.update_customer(
        migrated_session,
        user,
        hospital.id,
        customers.CustomerDetails(hospital.name, route_id=source.id),
    )
    add("BATCH", 10)
    bill = save(is_cash=False, customer_id=hospital.id)
    before = columns(bill)
    assert (
        routes.move_customers_to_route(migrated_session, user, source.id, target.id)
        == 1
    )
    migrated_session.expire_all()
    assert hospital.route_id == target.id
    assert columns(bill) == before
    assert list(migrated_session.scalars(select(BillEditAudit))) == []
    with pytest.raises(NotAllowed):
        routes.delete_route(migrated_session, user, source.id)
