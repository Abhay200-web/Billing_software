"""Database models, one module per area.

Import each model module here as it is added, so Alembic sees its tables.
"""

from pharmacy.db.models import (
    accounts,
    backup,
    billing,
    claims,
    masters,
    messages,
    purchase,
    receipts,
    sales,
    security,
    settings,
    stock,
)

__all__ = [
    "accounts",
    "backup",
    "billing",
    "claims",
    "masters",
    "messages",
    "purchase",
    "receipts",
    "sales",
    "security",
    "settings",
    "stock",
]
