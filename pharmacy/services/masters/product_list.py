"""Product-list data for printing (WP03-B4); rendering belongs to the UI."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.db.models.masters import Company, Product


@dataclass(frozen=True)
class ProductListRow:
    code: str
    name: str
    company_code: str
    company_name: str
    packing: str
    mrp: Decimal
    purchase_rate: Decimal
    sales_rate: Decimal
    ptr: Decimal


def product_list(session: Session) -> list[ProductListRow]:
    """Return current product details sorted by name, then code for ties."""
    rows = session.execute(
        select(
            Product.code,
            Product.name,
            Company.code,
            Company.name,
            Product.packing,
            Product.mrp,
            Product.purchase_rate,
            Product.sales_rate,
            Product.ptr,
        )
        .join(Company, Product.company_id == Company.id)
        .order_by(Product.name, Product.code)
    )
    return [ProductListRow(*row) for row in rows]
