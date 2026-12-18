"""Administrator-only Drive connection (WP14-B5, FR-BKP-03/04/09).

Call outside a document transaction. The Desktop OAuth file is supplied privately
by the shop. Credentials live only in this Windows user's Credential Manager.
Uploads, encryption and retention belong to the other WP14 services.
"""

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Protocol

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build
from sqlalchemy.orm import Session

from pharmacy.common.errors import InvalidInput, NotAllowed, SendFailed
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.security import activity
from pharmacy.services.security.permissions import require_administrator

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
KEYRING_SERVICE = "Billing Software Google Drive"
KEYRING_ACCOUNT = "connection"
_LOCK = RLock()


class CredentialStore(Protocol):
    """The keyring interface, injectable for tests without touching the vault."""

    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


@contextmanager
def _private_oauth_logs() -> Iterator[None]:
    # The SDK logs the callback URL (including its code) at INFO and tokens at
    # DEBUG. Silence these namespaces even when application debugging is on.
    names = (
        "google_auth_oauthlib",
        "oauthlib",
        "requests_oauthlib",
        "google.auth",
        "google.oauth2",
    )
    loggers = [logging.getLogger(name) for name in names]
    loggers.extend(
        logger
        for name, logger in list(logging.Logger.manager.loggerDict.items())
        if isinstance(logger, logging.Logger)
        and any(name.startswith(prefix + ".") for prefix in names)
    )
    levels = [(logger, logger.level) for logger in loggers]
    try:
        for logger, _ in levels:
            logger.setLevel(logging.CRITICAL + 1)
        yield
    finally:
        for logger, level in levels:
            logger.setLevel(level)


class GoogleOAuth:
    """Google SDK boundary. Tests substitute a fake for all network work."""

    def authorize(self, config: dict) -> Credentials:
        with _private_oauth_logs():
            flow = InstalledAppFlow.from_client_config(
                config, scopes=[DRIVE_SCOPE], autogenerate_code_verifier=True
            )
            return flow.run_local_server(
                host="127.0.0.1",
                bind_addr="127.0.0.1",
                port=0,
                timeout_seconds=180,
                authorization_prompt_message="",
                success_message="Google Drive sign-in finished. You may close this tab.",
                open_browser=True,
                access_type="offline",
                prompt="consent select_account",
            )

    def refresh(self, credentials: Credentials) -> None:
        with _private_oauth_logs():
            credentials.refresh(Request())

    def client(self, credentials: Credentials) -> Resource:
        return build(
            "drive",
            "v3",
            credentials=credentials,
            cache_discovery=False,
            static_discovery=True,
        )


def _store(store: CredentialStore | None) -> CredentialStore:
    if store is not None:
        return store
    if sys.platform != "win32":
        raise SendFailed("Google Drive connection needs Windows Credential Manager.")
    # Select the Windows vault explicitly instead of allowing a plaintext
    # fallback backend selected by user configuration.
    from keyring.backends.Windows import WinVaultKeyring

    return WinVaultKeyring()


def _administrator(session: Session, user: User) -> User:
    if session.new or session.dirty or session.deleted:
        raise InvalidInput("Save or cancel pending changes before connecting Drive.")
    if session.get(User, user.id, populate_existing=True) is None:
        raise NotAllowed()
    return require_administrator(session, user)


def _read(store: CredentialStore) -> str | None:
    try:
        return store.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except Exception:  # noqa: BLE001 - Windows backends expose several native error types.
        raise SendFailed(
            "Windows could not read the Google Drive connection."
        ) from None


def _write(store: CredentialStore, value: str | None) -> None:
    try:
        if value is None:
            store.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
        else:
            store.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, value)
    except Exception:  # noqa: BLE001 - Never expose vault exception text or its secrets.
        raise SendFailed(
            "Windows could not update the Google Drive connection."
        ) from None


def _save(
    session: Session,
    user: User,
    store: CredentialStore,
    previous: str | None,
    value: str | None,
    action: str,
) -> None:
    # Serialize vault changes and compensate if the database audit cannot commit.
    _write(store, value)
    try:
        with unit_of_work(session):
            activity.log(session, user, "backup", action)
    except Exception:
        _write(store, previous)
        raise


def _validate_credentials(credentials: Credentials) -> None:
    if (
        not credentials.refresh_token
        or not credentials.client_id
        or not credentials.client_secret
        or set(credentials.scopes or ()) != {DRIVE_SCOPE}
        or (
            credentials.granted_scopes is not None
            and set(credentials.granted_scopes) != {DRIVE_SCOPE}
        )
        or credentials.token_uri != "https://oauth2.googleapis.com/token"
    ):
        raise InvalidInput(
            "Connect Google Drive again with the app's file-only access."
        )


def _client_config(path: Path) -> dict:
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        installed = config["installed"]
        valid = (
            isinstance(installed, dict)
            and all(
                isinstance(installed.get(key), str) and installed[key].strip()
                for key in ("client_id", "client_secret")
            )
            and installed.get("auth_uri")
            in {
                "https://accounts.google.com/o/oauth2/auth",
                "https://accounts.google.com/o/oauth2/v2/auth",
            }
            and installed.get("token_uri") == "https://oauth2.googleapis.com/token"
        )
    except (OSError, ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise InvalidInput("Choose the Google OAuth Desktop app client JSON file.")
    # The SDK prioritizes a "web" entry if both types are present. Pass only
    # the validated Desktop configuration to enforce the installed-app flow.
    return {"installed": installed}


def connect_drive(
    session: Session,
    user: User,
    client_file: Path,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> Resource:
    """Sign in through the browser and remember this PC's shop connection."""
    with _LOCK:
        actor = _administrator(session, user)
        config = _client_config(client_file)
        vault = _store(store)
        previous = _read(vault)
        adapter = oauth or GoogleOAuth()
        try:
            credentials = adapter.authorize(config)
            _validate_credentials(credentials)
            if not credentials.valid:
                raise InvalidInput(
                    "Google did not finish sign-in. Please connect again."
                )
            client = adapter.client(credentials)
        except InvalidInput:
            raise
        except Exception:  # noqa: BLE001 - Sanitize errors across the external OAuth boundary.
            # OAuth exception text may contain codes, tokens or client secrets.
            raise SendFailed(
                "Google sign-in failed or timed out. Please try again."
            ) from None
        # Browser sign-in can take minutes. Check permission again before saving.
        actor = _administrator(session, actor)
        _save(
            session,
            actor,
            vault,
            previous,
            credentials.to_json(),
            "Connect Google Drive",
        )
        return client


def drive_client(
    session: Session,
    user: User,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> Resource:
    """Reconnect without a browser, refreshing the saved token when necessary."""
    with _LOCK:
        actor = _administrator(session, user)
        vault = _store(store)
        saved = _read(vault)
        if saved is None:
            raise NotAllowed("Connect Google Drive before using Drive backup.")
        try:
            info = json.loads(saved)
            credentials = Credentials.from_authorized_user_info(info)
            _validate_credentials(credentials)
        except (ValueError, TypeError, AttributeError):
            raise InvalidInput(
                "The saved connection is invalid. Connect Google Drive again."
            ) from None
        adapter = oauth or GoogleOAuth()
        refreshed = not credentials.valid
        try:
            if refreshed:
                adapter.refresh(credentials)
                _validate_credentials(credentials)
                if not credentials.valid:
                    raise SendFailed("Connect Google Drive again.")
            client = adapter.client(credentials)
        except RefreshError as error:
            if error.retryable:
                raise SendFailed(
                    "Google Drive is temporarily unavailable. Try again later."
                ) from None
            raise SendFailed(
                "Google access has expired or was revoked. Connect Google Drive again."
            ) from None
        except (InvalidInput, SendFailed):
            raise
        except Exception:  # noqa: BLE001 - SDK errors can include response bodies and tokens.
            raise SendFailed(
                "Could not reach Google Drive. Check the connection and try again."
            ) from None
        if refreshed:
            actor = _administrator(session, actor)
            _save(
                session,
                actor,
                vault,
                saved,
                credentials.to_json(),
                "Refresh Google Drive connection",
            )
        return client


def disconnect_drive(
    session: Session,
    user: User,
    *,
    store: CredentialStore | None = None,
) -> None:
    """Remove the saved connection from this Windows user's vault."""
    with _LOCK:
        actor = _administrator(session, user)
        vault = _store(store)
        saved = _read(vault)
        if saved is not None:
            _save(session, actor, vault, saved, None, "Disconnect Google Drive")


def is_connected(
    session: Session,
    user: User,
    *,
    store: CredentialStore | None = None,
) -> bool:
    """Report whether a credential is stored, without network access."""
    with _LOCK:
        _administrator(session, user)
        return _read(_store(store)) is not None
