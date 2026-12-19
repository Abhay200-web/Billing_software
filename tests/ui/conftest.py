"""Run the screens without a display, and record messages instead of showing them."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from pharmacy.db.engine import make_session_factory
from pharmacy.services.security import passwords, users
from pharmacy.ui.common import messages, printing
from pharmacy.ui.common.screens import AppContext

PASSWORD = "secret-1"


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    monkeypatch.setattr(passwords, "ITERATIONS", 1000)


@pytest.fixture(autouse=True)
def shown(monkeypatch):
    """Messages the user would have seen. Questions are answered Yes."""
    seen: list[str] = []
    monkeypatch.setattr(messages, "show_error", lambda parent, text: seen.append(text))
    monkeypatch.setattr(messages, "show_info", lambda parent, text: seen.append(text))
    monkeypatch.setattr(messages, "confirm", lambda parent, text: True)
    return seen


@pytest.fixture
def session_factory(migrated_engine):
    return make_session_factory(migrated_engine)


@pytest.fixture
def admin(session_factory):
    with session_factory() as session:
        return users.create_first_administrator(session, "boss", PASSWORD)


@pytest.fixture
def context(session_factory, admin):
    return AppContext(session_factory, admin)


@pytest.fixture
def previews(monkeypatch):
    """The pages that would have opened in the print preview."""
    seen: list[str] = []
    monkeypatch.setattr(printing, "preview", lambda parent, html: seen.append(html))
    return seen
