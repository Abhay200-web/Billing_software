"""The B2 migration preserves existing headers and refuses ambiguous duplicates."""

import datetime as dt
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import MetaData, Table, inspect, select

from pharmacy.db.engine import create_db_engine
from tests.conftest import alembic_config


def old_database(db_url, *, duplicate=False):
    config = alembic_config(db_url)
    command.upgrade(config, "wp06_purchase")
    engine = create_db_engine(db_url)
    try:
        metadata = MetaData()
        suppliers = Table("suppliers", metadata, autoload_with=engine)
        headers = Table("purchase_headers", metadata, autoload_with=engine)
        with engine.begin() as connection:
            connection.execute(
                suppliers.insert().values(
                    id=1,
                    code="1",
                    name="SAMPLE SUPPLIER",
                    address_line_1="",
                    address_line_2="",
                    address_line_3="",
                    phone="",
                    gstin="",
                )
            )
            row = {
                "id": 1,
                "financial_year": 2026,
                "number": 1,
                "entry_date": dt.date(2026, 12, 13),
                "invoice_number": "INV-1",
                "invoice_date": dt.date(2026, 12, 12),
                "supplier_id": 1,
                "supplier_name": "SAMPLE SUPPLIER",
                "supplier_gstin": "",
                "tax_mode": "cgst_sgst",
                "created_at": dt.datetime(2026, 12, 13, 10, 30),
            }
            for name in (
                "gross",
                "discount",
                "taxable",
                "cgst",
                "sgst",
                "igst",
                "other_charges",
                "calculated_total",
                "supplier_invoice_total",
                "rounding",
                "net",
            ):
                row[name] = Decimal("0.00")
            connection.execute(headers.insert().values(**row))
            if duplicate:
                connection.execute(
                    headers.insert().values(**(row | {"id": 2, "number": 2}))
                )
    finally:
        engine.dispose()
    return config


def test_existing_purchase_gains_false_cancelled_flag_without_other_changes(db_url):
    config = old_database(db_url)
    command.upgrade(config, "head")
    engine = create_db_engine(db_url)
    try:
        table = Table("purchase_headers", MetaData(), autoload_with=engine)
        with engine.connect() as connection:
            row = connection.execute(select(table)).mappings().one()
            assert row["is_cancelled"] is False
            assert (row["number"], row["financial_year"], row["invoice_number"]) == (
                1,
                2026,
                "INV-1",
            )
            assert row["created_at"] == dt.datetime(2026, 12, 13, 10, 30)
    finally:
        engine.dispose()


def test_duplicates_refuse_upgrade_before_altering_or_deleting_data(db_url):
    config = old_database(db_url, duplicate=True)
    with pytest.raises(RuntimeError, match="Resolve duplicate supplier invoices"):
        command.upgrade(config, "head")
    engine = create_db_engine(db_url)
    try:
        assert "is_cancelled" not in {
            column["name"] for column in inspect(engine).get_columns("purchase_headers")
        }
        table = Table("purchase_headers", MetaData(), autoload_with=engine)
        with engine.connect() as connection:
            assert len(connection.execute(select(table)).all()) == 2
    finally:
        engine.dispose()
