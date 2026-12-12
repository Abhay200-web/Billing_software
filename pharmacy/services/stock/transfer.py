"""Product transfer: move products to another company (WP05-B4, FR-STK-04).

As in the legacy program, the product gets the next free code of the new
company. It keeps its id, so its batches, stock, stock history and old bills
follow it. Its division belongs to the old company, so it is cleared. The MFR
printed on bills is not changed; edit the product if it must change.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Company, Product
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import ProductTransfer
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import get_or_not_found
from pharmacy.services.masters.products import PRODUCT_CODE_TAKEN, next_item_number
from pharmacy.services.security import activity

SCREEN_TRANSFER = "product transfer"


def transfer_product(
    session: Session, user: User, product_id: int, company_id: int
) -> ProductTransfer:
    """Move one product to another company."""
    with unit_of_work(session, on_conflict=PRODUCT_CODE_TAKEN):
        product = get_or_not_found(session, Product, product_id, "product")
        company = get_or_not_found(session, Company, company_id, "company")
        if product.company_id == company.id:
            raise InvalidInput(f"{product.name} is already in {company.name}.")
        return _move(session, user, product, company)


def transfer_company_products(
    session: Session, user: User, source_id: int, company_id: int
) -> list[ProductTransfer]:
    """Move every product of one company to another, all or nothing."""
    with unit_of_work(session, on_conflict=PRODUCT_CODE_TAKEN):
        source = get_or_not_found(session, Company, source_id, "company")
        company = get_or_not_found(session, Company, company_id, "company")
        if source.id == company.id:
            raise InvalidInput("Choose two different companies.")
        products = session.scalars(
            select(Product)
            .where(Product.company_id == source.id)
            .order_by(Product.code)
        ).all()
        return [_move(session, user, product, company) for product in products]


def _move(
    session: Session, user: User, product: Product, company: Company
) -> ProductTransfer:
    old_code = product.code
    new_code = company.code + next_item_number(session, company.id)
    product.company = company
    product.code = new_code
    product.division_id = None
    transfer = ProductTransfer(product=product, old_code=old_code, new_code=new_code)
    session.add(transfer)
    session.flush()  # the next product must see this code as taken
    details = f"product: {old_code} to {new_code} {product.name}"
    activity.log(session, user, SCREEN_TRANSFER, "Transfer product", details)
    return transfer
