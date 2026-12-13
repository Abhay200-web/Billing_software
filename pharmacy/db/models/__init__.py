"""Database models, one module per area.

Import each model module here as it is added, so Alembic sees its tables.
"""

from pharmacy.db.models import (
    billing,
    masters,
    messages,
    purchase,
    receipts,
    security,
    settings,
    stock,
)

__all__ = [
    "billing",
    "masters",
    "messages",
    "purchase",
    "receipts",
    "security",
    "settings",
    "stock",
]
