"""Save purchases with stock and latest prices atomically (WP06-B1, FR-PUR-01)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from pharmacy.common.errors import InvalidInput
from pharmacy.db.models.masters import Product, Supplier
from pharmacy.db.models.purchase import Purchase, PurchaseLine
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.masters._common import clean_text, get_or_not_found
from pharmacy.services.masters.products import ProductPrices, set_latest_prices
from pharmacy.services.masters.taxes import TaxRates, tax_for_code
from pharmacy.services.numbering import CounterName, financial_year, next_number
from pharmacy.services.purchase import calculator
from pharmacy.services.purchase.calculator import (
    DiscountKind,
    LineInput,
    PurchaseAmounts,
    TaxMode,
)
from pharmacy.services.security import activity
from pharmacy.services.stock.batches import create_batch
from pharmacy.services.stock.posting import Movement, Reason, post

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class PurchaseItem:
    product_id: int
    batch_no: str
    expiry_date: dt.date | None
    prices: ProductPrices
    quantity: int
    free_quantity: int = 0
    tax_code: str | None = None
    discount_kind: DiscountKind = DiscountKind.PERCENT
    discount_value: Decimal = ZERO


@dataclass(frozen=True)
class PurchaseRequest:
    entry_date: dt.date
    supplier_id: int
    invoice_number: str
    invoice_date: dt.date
    items: Sequence[PurchaseItem]
    supplier_invoice_total: Decimal
    tax_mode: TaxMode | None = None
    other_charges: Decimal = ZERO


@dataclass(frozen=True)
class _Item:
    request: PurchaseItem
    product: Product
    prices: ProductPrices
    rates: TaxRates
    tax_code: str


def suggested_tax_mode(supplier: Supplier) -> TaxMode:
    """B12: a suggestion only; the user can explicitly override it per invoice."""
    gstin = supplier.gstin.strip()
    return TaxMode.IGST if gstin and not gstin.startswith("32") else TaxMode.CGST_SGST


def preview_purchase(session: Session, request: PurchaseRequest) -> PurchaseAmounts:
    """Validate and calculate without issuing a number or changing stock/prices."""
    return _prepare(session, request)[3]


def save_purchase(session: Session, user: User, request: PurchaseRequest) -> Purchase:
    with unit_of_work(
        session,
        on_conflict="Another purchase was saved just now. Save this purchase again.",
    ):
        # Lock/reserve first, before reading prices that another purchase may change.
        number = next_number(session, CounterName.PURCHASE, request.entry_date)
        supplier, mode, items, amounts = _prepare(session, request)
        purchase = Purchase(
            financial_year=financial_year(request.entry_date),
            number=number,
            entry_date=request.entry_date,
            invoice_number=clean_text(
                request.invoice_number, "supplier invoice number", 15, required=True
            ),
            invoice_date=request.invoice_date,
            supplier=supplier,
            supplier_name=supplier.name,
            supplier_gstin=supplier.gstin,
            tax_mode=mode.value,
            supplier_invoice_total=amounts.net,
        )
        for name in (
            "gross",
            "discount",
            "taxable",
            "cgst",
            "sgst",
            "igst",
            "other_charges",
            "calculated_total",
            "rounding",
            "net",
        ):
            setattr(purchase, name, getattr(amounts, name))
        session.add(purchase)
        movements = []
        for line_no, (item, sums) in enumerate(
            zip(items, amounts.lines, strict=True), 1
        ):
            product, prices, source = item.product, item.prices, item.request
            changed = {
                f"{name}_changed": getattr(product, name) != getattr(prices, name)
                for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
            }
            batch = create_batch(
                session,
                product,
                source.batch_no,
                source.expiry_date,
                prices,
                request.entry_date,
            )
            purchase.lines.append(
                PurchaseLine(
                    line_no=line_no,
                    product=product,
                    batch=batch,
                    batch_no=batch.batch_no,
                    expiry_date=batch.expiry_date,
                    mrp=prices.mrp,
                    purchase_rate=prices.purchase_rate,
                    sales_rate=prices.sales_rate,
                    ptr=prices.ptr,
                    **changed,
                    quantity=source.quantity,
                    free_quantity=source.free_quantity,
                    discount_kind=calculator.discount_kind(source.discount_kind).value,
                    discount_value=calculator.money(source.discount_value, "discount"),
                    tax_code=item.tax_code,
                    cgst_percent=item.rates.cgst,
                    sgst_percent=item.rates.sgst,
                    igst_percent=item.rates.igst,
                    gross=sums.gross,
                    discount=sums.discount,
                    taxable=sums.taxable,
                    cgst=sums.cgst,
                    sgst=sums.sgst,
                    igst=sums.igst,
                    total=sums.total,
                )
            )
            set_latest_prices(product, prices)
            movements.append(Movement(batch, source.quantity + source.free_quantity))
        post(
            session,
            movements,
            Reason.PURCHASE,
            f"{purchase.financial_year}/{purchase.number}",
            request.entry_date,
        )
        activity.log(
            session,
            user,
            "purchase",
            "Save purchase",
            f"purchase {purchase.financial_year}/{purchase.number}, "
            f"invoice {purchase.invoice_number}, Rs {purchase.net}",
        )
    return purchase


def purchase_for_id(session: Session, purchase_id: int) -> Purchase:
    """Load historical line snapshots; product/company links remain current."""
    purchase = get_or_not_found(session, Purchase, purchase_id, "purchase")
    return purchase


def search_purchases(
    session: Session, supplier_id: int | None = None
) -> list[Purchase]:
    query = select(Purchase).order_by(
        Purchase.entry_date, Purchase.financial_year, Purchase.number
    )
    if supplier_id is not None:
        query = query.where(Purchase.supplier_id == supplier_id)
    return list(session.scalars(query.options(joinedload(Purchase.supplier))))


def _prepare(
    session: Session, request: PurchaseRequest
) -> tuple[Supplier, TaxMode, list[_Item], PurchaseAmounts]:
    financial_year(request.entry_date)
    financial_year(request.invoice_date)
    clean_text(request.invoice_number, "supplier invoice number", 15, required=True)
    supplier = get_or_not_found(session, Supplier, request.supplier_id, "supplier")
    session.refresh(supplier)
    mode = calculator.tax_mode(
        request.tax_mode
        if request.tax_mode is not None
        else suggested_tax_mode(supplier)
    )
    prepared, inputs = [], []
    for source in request.items:
        for quantity in (source.quantity, source.free_quantity):
            if type(quantity) is not int or not 0 <= quantity <= 2**63 - 1:
                raise InvalidInput(
                    "Enter whole quantities of 0 or more within the supported range."
                )
        if not 0 < source.quantity + source.free_quantity <= 2**63 - 1:
            raise InvalidInput("Enter a paid or free quantity greater than 0.")
        product = get_or_not_found(session, Product, source.product_id, "product")
        session.refresh(product)
        clean_text(source.batch_no, "batch number", 15, required=True)
        if source.expiry_date is None:
            if not product.no_expiry:
                raise InvalidInput(f"Enter the expiry of {product.name}.")
        elif type(source.expiry_date) is not dt.date:
            raise InvalidInput("Enter the expiry as a date, without a time.")
        prices = ProductPrices(
            **{
                name: calculator.money(getattr(source.prices, name), name)
                for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
            }
        )
        tax_code = product.tax.code if source.tax_code is None else source.tax_code
        rates = tax_for_code(session, tax_code)
        tax_code = tax_code.strip().upper()
        prepared.append(_Item(source, product, prices, rates, tax_code))
        inputs.append(
            LineInput(
                source.quantity,
                prices.purchase_rate,
                rates,
                source.discount_kind,
                source.discount_value,
            )
        )
    # ASSUMPTION B12: tax-exclusive purchase rates; shop confirmation pending.
    amounts = calculator.calculate_purchase(
        inputs, mode, request.supplier_invoice_total, request.other_charges
    )
    return supplier, mode, prepared, amounts
