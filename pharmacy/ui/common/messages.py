"""Messages shown to the user, in plain language (NFR-USA-03)."""

import logging
from collections.abc import Callable

from PySide6.QtWidgets import QMessageBox, QWidget

from pharmacy.common.errors import BusinessError

logger = logging.getLogger(__name__)

TITLE = "Pharmacy Billing System"
UNEXPECTED = "Something went wrong and nothing was changed. Try again."


def show_error(parent: QWidget | None, message: str) -> None:
    QMessageBox.warning(parent, TITLE, message)


def show_info(parent: QWidget | None, message: str) -> None:
    QMessageBox.information(parent, TITLE, message)


def confirm(parent: QWidget | None, question: str) -> bool:
    """Ask a yes or no question. The default is No."""
    answer = QMessageBox.question(
        parent,
        TITLE,
        question,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes


def run_action(parent: QWidget | None, action: Callable[[], object]) -> bool:
    """Run a service call. Show any error and return False."""
    try:
        action()
    except BusinessError as error:
        show_error(parent, error.message)
        return False
    except Exception:
        logger.exception("Unexpected error")
        show_error(parent, UNEXPECTED)
        return False
    return True
