"""Products: the shop's item list (WP03-B1, FR-MST-01).

Rules taken from the legacy product form:
- A product code is the company code (3 digits) and an item number (4 digits).
  The code and the company are not changed here. Moving a product to another
  company is a product transfer (WP05-B4).
- Two products may have the same name, but never the same code.
- Nobody types prices here. Each purchase sets the latest prices.
"""

from dataclasses import dataclass, fields
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotFound
from pharmacy.common.money import round_rupees
from pharmacy.db.models.masters import (
    Category,
    Company,
    Content,
    Division,
    Product,
    Tax,
)
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import (
    clean_number_code,
    clean_text,
    ensure_unused,
    get_or_not_found,
    next_code,
)
from pharmacy.services.security import activity

SCREEN_PRODUCTS = "products"
HIGHEST_ITEM_NUMBER = 9_999
ITEM_NUMBER_WIDTH = 4
HSN_LENGTHS = (4, 6, 8)
MFR_LENGTH = 5
HIGHEST_PRICE = Decimal("9999999999.99")

PRODUCT_CODE_TAKEN = "That product code is already used."
PRODUCT_IN_USE = "This product is used by other records, so it cannot be deleted."


@dataclass(frozen=True)
class ProductDetails:
    """Everything on the product form except the company and the item number."""

    name: str
    tax_id: int
    hsn_code: str
    mfr: str = ""  # empty: the company's short name
    packing: str = ""
    strip_size: int = 1
    division_id: int | None = None
    category_id: int | None = None
    content_id: int | None = None
    rack_no: str = ""
    reorder_level: int = 0
    no_expiry: bool = False
    company_own_code: str = ""
    low_margin: bool = False


@dataclass(frozen=True)
class ProductPrices:
    """The latest prices, in rupees with at most 2 decimals."""

    mrp: Decimal
    purchase_rate: Decimal
    sales_rate: Decimal
    ptr: Decimal


def next_item_number(session: Session, company_id: int) -> str:
    """Suggest the item number for a new product of this company."""
    company = get_or_not_found(session, Company, company_id, "company")
    codes = session.scalars(
        select(Product.code).where(Product.company_id == company.id)
    )
    numbers = (code.removeprefix(company.code) for code in codes)
    return next_code(numbers, HIGHEST_ITEM_NUMBER, ITEM_NUMBER_WIDTH)


def create_product(
    session: Session,
    user: User,
    company_id: int,
    item_number: str,
    details: ProductDetails,
) -> Product:
    with unit_of_work(session, on_conflict=PRODUCT_CODE_TAKEN):
        company = get_or_not_found(session, Company, company_id, "company")
        number = clean_number_code(
            item_number, "item number", HIGHEST_ITEM_NUMBER, ITEM_NUMBER_WIDTH
        )
        product = Product(code=company.code + number, company=company)
        _fill(session, product, company, details)
        if session.scalar(select(Product.id).where(Product.code == product.code)):
            raise InvalidInput(PRODUCT_CODE_TAKEN)
        session.add(product)
        _log(session, user, "Create product", product)
        return product


def update_product(
    session: Session, user: User, product_id: int, details: ProductDetails
) -> Product:
    """Replace the details. The code, the company and the prices stay the same."""
    with unit_of_work(session):
        product = get_or_not_found(session, Product, product_id, "product")
        _fill(session, product, product.company, details)
        _log(session, user, "Update product", product)
        return product


def delete_product(session: Session, user: User, product_id: int) -> None:
    with unit_of_work(session, on_conflict=PRODUCT_IN_USE):
        product = get_or_not_found(session, Product, product_id, "product")
        ensure_unused(session, product, PRODUCT_IN_USE)
        session.delete(product)
        _log(session, user, "Delete product", product)


def search_products(
    session: Session, text: str = "", company_id: int | None = None
) -> list[Product]:
    """Find by part of the code or name, sorted by name."""
    key = text.strip().upper()
    query = select(Product).order_by(Product.name, Product.code)
    if company_id is not None:
        query = query.where(Product.company_id == company_id)
    if key:
        query = query.where(
            or_(
                Product.code.contains(key, autoescape=True),
                Product.name.contains(key, autoescape=True),
            )
        )
    return list(session.scalars(query))


def product_for_code(session: Session, code: str) -> Product:
    """Return one product, for purchase and billing."""
    key = code.strip()
    product = session.scalars(select(Product).where(Product.code == key)).one_or_none()
    if product is None:
        raise NotFound(f"There is no product with the code '{key}'.")
    return product


def set_latest_prices(product: Product, prices: ProductPrices) -> None:
    """Set the latest prices. Purchase entry calls this before it commits.

    It does not commit, so the prices are saved or undone with the purchase.
    """
    set_prices(product, prices)


def set_prices(row: Product | Batch, prices: ProductPrices) -> None:
    """Check all four prices, then set them on a product or a batch."""
    checked = {
        field.name: _check_price(getattr(prices, field.name))
        for field in fields(prices)
    }
    for name, price in checked.items():
        setattr(row, name, price)


def _fill(
    session: Session, product: Product, company: Company, details: ProductDetails
) -> None:
    product.name = clean_text(details.name, "product name", 50, required=True)
    product.hsn_code = _hsn_code(details.hsn_code)
    product.tax = get_or_not_found(session, Tax, details.tax_id, "tax code")
    product.division_id = _division_id(session, company, details.division_id)
    product.category_id = _optional_id(
        session, Category, details.category_id, "category"
    )
    product.content_id = _optional_id(session, Content, details.content_id, "content")
    product.mfr = (
        clean_text(details.mfr, "MFR", MFR_LENGTH) or company.short_name[:MFR_LENGTH]
    )
    product.packing = clean_text(details.packing, "packing", 20)
    product.rack_no = clean_text(details.rack_no, "rack number", 10)
    product.company_own_code = clean_text(
        details.company_own_code, "company's own code", 15
    )
    if details.strip_size < 1:
        raise InvalidInput("The strip size must be 1 or more.")
    if details.reorder_level < 0:
        raise InvalidInput("The reorder level cannot be less than 0.")
    product.strip_size = details.strip_size
    product.reorder_level = details.reorder_level
    product.no_expiry = details.no_expiry
    product.low_margin = details.low_margin


def _hsn_code(text: str) -> str:
    code = text.strip()
    if not code:
        raise InvalidInput("Enter the HSN code.")
    if not (code.isascii() and code.isdecimal()) or len(code) not in HSN_LENGTHS:
        raise InvalidInput("The HSN code must have 4, 6 or 8 digits.")
    return code


def _division_id(
    session: Session, company: Company, division_id: int | None
) -> int | None:
    if division_id is None:
        return None
    division = get_or_not_found(session, Division, division_id, "division")
    if division.company_id != company.id:
        raise InvalidInput("That division belongs to another company.")
    return division.id


def _optional_id(
    session: Session,
    model: type[Category] | type[Content],
    row_id: int | None,
    label: str,
) -> int | None:
    if row_id is None:
        return None
    return get_or_not_found(session, model, row_id, label).id


def _check_price(price: Decimal) -> Decimal:
    """Refuse a wrong price. It is never rounded without the user knowing."""
    rounded = round_rupees(price)
    if rounded != price:
        raise InvalidInput("A price can have at most 2 decimals.")
    if not 0 <= rounded <= HIGHEST_PRICE:
        raise InvalidInput(f"A price must be from 0 to {HIGHEST_PRICE}.")
    return rounded


def _log(session: Session, user: User, action: str, product: Product) -> None:
    details = f"product: {product.code} {product.name}"
    activity.log(session, user, SCREEN_PRODUCTS, action, details)
