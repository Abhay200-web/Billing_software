"""Save purchases with stock and latest prices atomically (WP06-B1, FR-PUR-01)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import extract, select, update
from sqlalchemy.orm import Session, joinedload

from pharmacy.common.errors import (
    ConfirmationNeeded,
    InvalidInput,
    NotAllowed,
    NotFound,
)
from pharmacy.db.models.masters import Product, Supplier
from pharmacy.db.models.purchase import (
    Purchase,
    PurchaseLine,
    PurchaseReturn,
    SupplierDebitNote,
    SupplierDebitNoteLine,
    SupplierPayment,
    SupplierPaymentLine,
)
from pharmacy.db.models.security import User
from pharmacy.db.models.stock import Batch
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
    line_id: int | None = None  # existing line identity when editing a purchase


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


def preview_purchase(
    session: Session, request: PurchaseRequest, *, purchase_id: int | None = None
) -> PurchaseAmounts:
    """Validate and calculate without issuing a number or changing stock/prices."""
    previous = None
    if purchase_id is not None:
        purchase = purchase_for_id(session, purchase_id)
        previous = {line.id: line for line in purchase.lines}
    return _prepare(session, request, previous, purchase_id=purchase_id)[3]


def save_purchase(
    session: Session,
    user: User,
    request: PurchaseRequest,
    *,
    confirmed: bool = False,
    today: dt.date | None = None,
) -> Purchase:
    with unit_of_work(
        session,
        on_conflict="Another purchase was saved just now. Save this purchase again.",
    ):
        number = next_number(session, CounterName.PURCHASE, request.entry_date)
        purchase = Purchase(
            financial_year=financial_year(request.entry_date), number=number
        )
        session.add(purchase)
        with session.no_autoflush:
            _fill_purchase(session, purchase, request, confirmed=confirmed, today=today)
        _log_purchase(session, user, "Save purchase", purchase)
    return purchase


def _fill_purchase(
    session: Session,
    purchase: Purchase,
    request: PurchaseRequest,
    previous_lines: dict[int, PurchaseLine] | None = None,
    *,
    confirmed: bool = False,
    today: dt.date | None = None,
) -> None:
    supplier, mode, items, amounts = _prepare(
        session,
        request,
        previous_lines,
        purchase_id=purchase.id,
        confirmed=confirmed,
        expiry_day=max(request.entry_date, today or dt.date.today()),
    )
    purchase.entry_date = request.entry_date
    purchase.invoice_number = clean_text(
        request.invoice_number, "supplier invoice number", 15, required=True
    )
    purchase.invoice_date = request.invoice_date
    purchase.supplier = supplier
    purchase.supplier_name = supplier.name
    purchase.supplier_gstin = supplier.gstin
    purchase.tax_mode = mode.value
    purchase.supplier_invoice_total = amounts.net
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
    original_prices = {
        item.product.id: {
            name: getattr(item.product, name)
            for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
        }
        for item in items
    }
    for line_no, (item, sums) in enumerate(zip(items, amounts.lines, strict=True), 1):
        product, prices, source = item.product, item.prices, item.request
        changed = {
            f"{name}_changed": original_prices[product.id][name]
            != getattr(prices, name)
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
        if source.quantity > 0:
            set_latest_prices(product, prices)
        movements.append(Movement(batch, source.quantity + source.free_quantity))
    post(
        session,
        movements,
        Reason.PURCHASE,
        f"{purchase.financial_year}/{purchase.number}",
        request.entry_date,
    )


def _log_purchase(
    session: Session, user: User, action: str, purchase: Purchase
) -> None:
    activity.log(
        session,
        user,
        "purchase",
        action,
        f"purchase {purchase.financial_year}/{purchase.number}, "
        f"invoice {purchase.invoice_number}, Rs {purchase.net}",
    )


def request_for_purchase(session: Session, purchase_id: int) -> PurchaseRequest:
    """Build an edit request from saved snapshots, never current batch prices."""
    purchase = purchase_for_id(session, purchase_id)
    return PurchaseRequest(
        entry_date=purchase.entry_date,
        supplier_id=purchase.supplier_id,
        invoice_number=purchase.invoice_number,
        invoice_date=purchase.invoice_date,
        items=[
            PurchaseItem(
                product_id=line.product_id,
                batch_no=line.batch_no,
                expiry_date=line.expiry_date,
                prices=ProductPrices(
                    line.mrp, line.purchase_rate, line.sales_rate, line.ptr
                ),
                quantity=line.quantity,
                free_quantity=line.free_quantity,
                tax_code=line.tax_code,
                discount_kind=DiscountKind(line.discount_kind),
                discount_value=line.discount_value,
                line_id=line.id,
            )
            for line in purchase.lines
        ],
        supplier_invoice_total=purchase.supplier_invoice_total,
        tax_mode=TaxMode(purchase.tax_mode),
        other_charges=purchase.other_charges,
    )


def edit_purchase(
    session: Session,
    user: User,
    purchase_id: int,
    request: PurchaseRequest,
    *,
    confirmed: bool = False,
    today: dt.date | None = None,
) -> Purchase:
    """Replace header/items atomically, reversing the old stock before reposting."""
    with unit_of_work(
        session,
        on_conflict="The purchase could not be changed. Refresh it and try again.",
    ):
        purchase = _changeable_purchase(session, purchase_id)
        if financial_year(request.entry_date) != purchase.financial_year:
            raise InvalidInput(
                "The entry date must stay in the purchase's financial year."
            )
        previous_lines = {line.id: line for line in purchase.lines}
        # Validate before touching stock; same-code existing lines keep saved tax rates.
        _prepare(
            session,
            request,
            previous_lines,
            purchase_id=purchase.id,
            confirmed=confirmed,
            expiry_day=max(request.entry_date, today or dt.date.today()),
        )
        _reverse_purchase_stock(session, purchase)
        purchase.lines.clear()
        session.flush()  # remove old line numbers before inserting their replacements
        with session.no_autoflush:
            _fill_purchase(
                session,
                purchase,
                request,
                previous_lines,
                confirmed=confirmed,
                today=today,
            )
        _log_purchase(session, user, "Edit purchase", purchase)
    return purchase


def cancel_purchase(session: Session, user: User, purchase_id: int) -> Purchase:
    """Keep the cancelled purchase and reverse its stock without reusing its number."""
    with unit_of_work(session):
        purchase = _changeable_purchase(session, purchase_id)
        product_ids = {line.product_id for line in purchase.lines}
        _reverse_purchase_stock(session, purchase)
        purchase.is_cancelled = True
        _restore_remaining_prices(session, purchase.id, product_ids)
        _log_purchase(session, user, "Cancel purchase", purchase)
    return purchase


def _changeable_purchase(session: Session, purchase_id: int) -> Purchase:
    session.execute(
        update(Purchase)
        .where(Purchase.id == purchase_id)
        .values(is_cancelled=Purchase.is_cancelled)
        .execution_options(synchronize_session=False)
    )
    purchase = session.get(Purchase, purchase_id, populate_existing=True)
    if purchase is None:
        raise NotFound("The purchase was not found.")
    if purchase.is_cancelled:
        raise NotAllowed("This purchase is cancelled.")
    active_return = session.scalar(
        select(PurchaseReturn.id)
        .where(
            PurchaseReturn.purchase_id == purchase_id,
            PurchaseReturn.is_cancelled.is_(False),
        )
        .limit(1)
    )
    if active_return is not None:
        raise NotAllowed(
            "Cancel this purchase's active returns before editing or cancelling it."
        )
    active_note = session.scalar(
        select(SupplierDebitNoteLine.id)
        .join(SupplierDebitNote, SupplierDebitNoteLine.note_id == SupplierDebitNote.id)
        .where(
            SupplierDebitNoteLine.purchase_id == purchase_id,
            SupplierDebitNote.is_cancelled.is_(False),
        )
        .limit(1)
    )
    if active_note is not None:
        raise NotAllowed(
            "Cancel this purchase's active supplier debit notes before editing or cancelling it."
        )
    active_payment = session.scalar(
        select(SupplierPaymentLine.id)
        .join(SupplierPayment, SupplierPaymentLine.payment_id == SupplierPayment.id)
        .where(
            SupplierPaymentLine.purchase_id == purchase_id,
            SupplierPayment.is_cancelled.is_(False),
        )
        .limit(1)
    )
    if active_payment is not None:
        raise NotAllowed(
            "Cancel this purchase's supplier payments before editing or cancelling it."
        )
    session.expire(purchase, ["lines"])
    return purchase


def _reverse_purchase_stock(session: Session, purchase: Purchase) -> None:
    movements = [
        Movement(
            session.get(Batch, line.batch_id, populate_existing=True),
            -(line.quantity + line.free_quantity),
        )
        for line in purchase.lines
    ]
    post(
        session,
        movements,
        Reason.PURCHASE,
        f"{purchase.financial_year}/{purchase.number}",
        purchase.entry_date,
    )


def _restore_remaining_prices(
    session: Session, cancelled_id: int, product_ids: set[int]
) -> None:
    query = (
        select(PurchaseLine)
        .join(Purchase, PurchaseLine.purchase_id == Purchase.id)
        .where(
            Purchase.id != cancelled_id,
            Purchase.is_cancelled.is_(False),
            PurchaseLine.product_id.in_(product_ids),
            PurchaseLine.quantity > 0,
        )
        .order_by(
            Purchase.entry_date.desc(),
            Purchase.number.desc(),
            PurchaseLine.line_no.desc(),
        )
        .execution_options(populate_existing=True)
    )
    restored = set()
    for line in session.scalars(query):
        if line.product_id in restored:
            continue
        product = get_or_not_found(session, Product, line.product_id, "product")
        session.refresh(product)
        set_latest_prices(
            product,
            ProductPrices(line.mrp, line.purchase_rate, line.sales_rate, line.ptr),
        )
        restored.add(line.product_id)
    # Aby chose to retain current prices when no active purchase remains.


def purchase_for_id(session: Session, purchase_id: int) -> Purchase:
    """Load historical line snapshots; product/company links remain current."""
    purchase = get_or_not_found(session, Purchase, purchase_id, "purchase")
    return purchase


def search_purchases(
    session: Session, supplier_id: int | None = None, *, include_cancelled: bool = False
) -> list[Purchase]:
    query = select(Purchase).order_by(
        Purchase.entry_date, Purchase.financial_year, Purchase.number
    )
    if supplier_id is not None:
        query = query.where(Purchase.supplier_id == supplier_id)
    if not include_cancelled:
        query = query.where(Purchase.is_cancelled.is_(False))
    return list(session.scalars(query.options(joinedload(Purchase.supplier))))


def _prepare(
    session: Session,
    request: PurchaseRequest,
    previous_lines: dict[int, PurchaseLine] | None = None,
    *,
    purchase_id: int | None = None,
    confirmed: bool = False,
    expiry_day: dt.date | None = None,
) -> tuple[Supplier, TaxMode, list[_Item], PurchaseAmounts]:
    financial_year(request.entry_date)
    financial_year(request.invoice_date)
    invoice_number = clean_text(
        request.invoice_number, "supplier invoice number", 15, required=True
    )
    duplicate = select(Purchase.id).where(
        Purchase.supplier_id == request.supplier_id,
        Purchase.invoice_number == invoice_number,
        extract("year", Purchase.invoice_date) == request.invoice_date.year,
        Purchase.is_cancelled.is_(False),
    )
    if purchase_id is not None:
        duplicate = duplicate.where(Purchase.id != purchase_id)
    if session.scalar(duplicate.limit(1)) is not None:
        raise InvalidInput(
            "That supplier invoice is already saved for this invoice year."
        )
    supplier = get_or_not_found(session, Supplier, request.supplier_id, "supplier")
    session.refresh(supplier)
    mode = calculator.tax_mode(
        request.tax_mode
        if request.tax_mode is not None
        else suggested_tax_mode(supplier)
    )
    prepared, inputs = [], []
    seen_lines = set()
    warnings = []
    for source in request.items:
        previous = None
        if source.line_id is not None:
            if previous_lines is None or source.line_id not in previous_lines:
                raise InvalidInput("That item does not belong to this purchase.")
            if source.line_id in seen_lines:
                raise InvalidInput("The same purchase item is included twice.")
            seen_lines.add(source.line_id)
            previous = previous_lines[source.line_id]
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
        elif expiry_day is not None and source.expiry_date < expiry_day:
            warnings.append(
                f"Expired stock: {product.name}, batch {source.batch_no.strip().upper()}."
            )
        prices = ProductPrices(
            **{
                name: calculator.money(getattr(source.prices, name), name)
                for name in ("mrp", "purchase_rate", "sales_rate", "ptr")
            }
        )
        tax_code = (
            (
                previous.tax_code
                if previous is not None and previous.product_id == product.id
                else product.tax.code
            )
            if source.tax_code is None
            else source.tax_code
        )
        tax_code = tax_code.strip().upper()
        if (
            previous is not None
            and previous.product_id == product.id
            and tax_code == previous.tax_code
        ):
            rates = TaxRates(
                previous.cgst_percent, previous.sgst_percent, previous.igst_percent
            )
        else:
            rates = tax_for_code(session, tax_code)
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
    if warnings and not confirmed:
        raise ConfirmationNeeded(tuple(dict.fromkeys(warnings)))
    return supplier, mode, prepared, amounts
