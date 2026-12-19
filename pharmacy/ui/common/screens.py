"""The one list of screens, read by the menu and by screen access (FR-SEC-02).

To add a screen: write its widget under ``ui/views/``, add a ``Screen`` to
``SCREENS`` with a factory that imports it, and use the same ``code`` for the
screen name in the service's activity log. The menu and the access check boxes
then show it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtWidgets import QWidget
from sqlalchemy.orm import Session

from pharmacy.db.models.security import User


@dataclass(frozen=True)
class AppContext:
    """What every screen gets: a way to open a session, and who is logged in."""

    session_factory: Callable[[], Session]
    user: User


@dataclass(frozen=True)
class Screen:
    code: str
    title: str
    group: str
    factory: Callable[[AppContext], QWidget]
    administrator_only: bool = False  # never granted to a restricted user


def _billing(context: AppContext) -> QWidget:
    from pharmacy.ui.views.billing.new_bill import NewBillScreen

    return NewBillScreen(context)


def _find_bill(context: AppContext) -> QWidget:
    from pharmacy.ui.views.billing.find_bill import FindBillScreen

    return FindBillScreen(context)


def _products(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.products import ProductsScreen

    return ProductsScreen(context)


def _companies(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.companies import CompaniesScreen

    return CompaniesScreen(context)


def _categories(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.code_name import CategoriesScreen

    return CategoriesScreen(context)


def _contents(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.code_name import ContentsScreen

    return ContentsScreen(context)


def _taxes(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.taxes import TaxesScreen

    return TaxesScreen(context)


def _stores(context: AppContext) -> QWidget:
    from pharmacy.ui.views.masters.code_name import StoresScreen

    return StoresScreen(context)


def _batches(context: AppContext) -> QWidget:
    from pharmacy.ui.views.stock.batches import BatchesScreen

    return BatchesScreen(context)


def _verification(context: AppContext) -> QWidget:
    from pharmacy.ui.views.stock.verification import VerificationScreen

    return VerificationScreen(context)


def _transfer(context: AppContext) -> QWidget:
    from pharmacy.ui.views.stock.transfer import TransferScreen

    return TransferScreen(context)


def _users(context: AppContext) -> QWidget:
    from pharmacy.ui.views.security.users import UsersScreen

    return UsersScreen(context)


def _activity_log(context: AppContext) -> QWidget:
    from pharmacy.ui.views.security.activity_log import ActivityLogScreen

    return ActivityLogScreen(context)


SCREENS: tuple[Screen, ...] = (
    Screen("billing", "New bill", "Sales", _billing),
    Screen("bill search", "Find a bill", "Sales", _find_bill),
    Screen("products", "Products", "Masters", _products),
    Screen("companies", "Companies", "Masters", _companies),
    Screen("categories", "Categories", "Masters", _categories),
    Screen("contents", "Contents", "Masters", _contents),
    Screen("taxes", "Tax codes", "Masters", _taxes),
    Screen("stores", "Stores", "Masters", _stores),
    Screen("batches", "Batches", "Stock", _batches),
    Screen("stock verification", "Stock verification", "Stock", _verification),
    Screen("product transfer", "Product transfer", "Stock", _transfer),
    Screen("users", "Users", "Security", _users, administrator_only=True),
    Screen(
        "activity_log",
        "Activity log",
        "Security",
        _activity_log,
        administrator_only=True,
    ),
)
