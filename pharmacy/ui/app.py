"""Create the initial desktop window and run the Qt event loop."""

import sys

from PySide6.QtWidgets import QApplication, QWidget


def main() -> int:
    """Open the application window and return its exit code when closed."""
    app = QApplication(sys.argv)

    window = QWidget()
    window.setWindowTitle("Pharmacy Billing System")
    window.resize(1000, 700)
    window.show()

    return app.exec()
