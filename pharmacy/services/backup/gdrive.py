"""Administrator-only Drive connection and encrypted backup (WP14-B5/B6).

Call outside a document transaction. The Desktop OAuth file is supplied privately
by the shop. Credentials live only in this Windows user's Credential Manager.
Uploads retain local snapshots and record recoverable attempts in backup_log.
"""

import hashlib
import json
import logging
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from typing import NoReturn, Protocol
from uuid import uuid4

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_httplib2 import AuthorizedHttp
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from httplib2 import Http
from sqlalchemy import update
from sqlalchemy.orm import Session

from pharmacy.common.errors import (
    BusinessError,
    InvalidInput,
    NotAllowed,
    NotFound,
    SendFailed,
)
from pharmacy.db.base import local_now
from pharmacy.db.models.backup import BackupLog
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services import settings
from pharmacy.services.backup import crypto, local, reminder
from pharmacy.services.backup.reminder import DriveBackup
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
        "googleapiclient",
        "google_auth_httplib2",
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
            http=AuthorizedHttp(credentials, http=Http(timeout=60)),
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
            raise SendFailed(_failure_message(error)) from None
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


BACKUP_FOLDER = "PharmacyBackups"
BACKUP_PROPERTIES = {"billing_software_backup": "v1"}
FOLDER_PROPERTIES = {"billing_software_backup_folder": "v1"}
_UPLOAD_FIELDS = "id,size,md5Checksum,appProperties,parents,trashed"
_DOWNLOAD_FIELDS = "id,size,md5Checksum,appProperties,trashed"


def _drive_id(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_-]+", value) is None:
        raise SendFailed(
            "Google Drive returned an invalid file reference. Please retry."
        )
    return value


class DriveStorage:
    """Drive v3 binary backup transport, using the connected drive.file client."""

    def __init__(self, client: Resource):
        self.files = client.files()

    def folder(self) -> str:
        query = (
            "trashed = false and mimeType = 'application/vnd.google-apps.folder' "
            "and name = 'PharmacyBackups' and appProperties has "
            "{ key='billing_software_backup_folder' and value='v1' }"
        )
        found = self.files.list(q=query, fields="files(id)", pageSize=1).execute()
        if found.get("files"):
            return _drive_id(found["files"][0]["id"])
        folder = self.files.create(
            body={
                "name": BACKUP_FOLDER,
                "mimeType": "application/vnd.google-apps.folder",
                "appProperties": FOLDER_PROPERTIES,
            },
            fields="id",
        ).execute()
        return _drive_id(folder["id"])

    def reserve_id(self) -> str:
        return _drive_id(
            self.files.generateIds(count=1, space="drive", type="files").execute()[
                "ids"
            ][0]
        )

    def upload(self, path: Path, file_id: str, folder_id: str, request_id: str) -> None:
        """Use a reserved ID, reconciling a lost response against stored content."""
        file_id, folder_id = _drive_id(file_id), _drive_id(folder_id)
        with path.open("rb") as content:
            checksum = hashlib.file_digest(
                content, lambda: hashlib.md5(usedforsecurity=False)
            ).hexdigest()
        properties = {**BACKUP_PROPERTIES, "backup_request_id": request_id}
        size = path.stat().st_size
        media = MediaFileUpload(
            str(path),
            mimetype="application/octet-stream",
            chunksize=1024 * 1024,
            resumable=True,
        )
        try:
            request = self.files.create(
                body={
                    "id": file_id,
                    "name": path.name,
                    "parents": [folder_id],
                    "mimeType": "application/octet-stream",
                    "appProperties": properties,
                },
                media_body=media,
                fields=_UPLOAD_FIELDS,
            )
            response = None
            while response is None:
                _, response = request.next_chunk(num_retries=2)
        except Exception as upload_error:  # noqa: BLE001 - Reconcile uncertain external upload outcomes.
            # A timeout or 409 can mean the reserved-ID upload already completed.
            # Reading that same ID cannot create a duplicate backup.
            try:
                response = self.files.get(
                    fileId=file_id, fields=_UPLOAD_FIELDS
                ).execute()
            except HttpError as lookup_error:
                if lookup_error.resp.status == 404:
                    raise upload_error from None
                raise
        finally:
            media.stream().close()
        if (
            response.get("id") != file_id
            or response.get("trashed", False)
            or response.get("md5Checksum") != checksum
            or int(response.get("size", -1)) != size
            or response.get("appProperties") != properties
            or folder_id not in response.get("parents", ())
        ):
            raise SendFailed("The uploaded backup could not be verified.")

    def backups(self) -> list[DriveBackup]:
        """Return only marked app-created binary backups, following every page."""
        query = (
            "trashed = false and mimeType = 'application/octet-stream' "
            "and appProperties has { key='billing_software_backup' and value='v1' }"
        )
        result = []
        page = None
        while True:
            response = self.files.list(
                q=query,
                pageToken=page,
                pageSize=1000,
                fields="nextPageToken,files(id,createdTime,appProperties,mimeType,trashed)",
            ).execute()
            for item in response.get("files", ()):
                if (
                    item.get("appProperties", {}).get("billing_software_backup") == "v1"
                    and item.get("mimeType") == "application/octet-stream"
                    and not item.get("trashed", False)
                ):
                    created = datetime.fromisoformat(item["createdTime"])
                    result.append(
                        DriveBackup(
                            _drive_id(item["id"]),
                            created.astimezone().replace(tzinfo=None),
                        )
                    )
            page = response.get("nextPageToken")
            if not page:
                return result

    def download(self, file_id: str, destination: Path) -> None:
        """Save one marked app-created backup to a new file, after checking it."""
        file_id = _drive_id(file_id)
        found = self.files.get(fileId=file_id, fields=_DOWNLOAD_FIELDS).execute()
        marked = found.get("appProperties", {}).get("billing_software_backup") == "v1"
        if found.get("id") != file_id or found.get("trashed", False) or not marked:
            raise NotFound("That backup is no longer in Google Drive.")
        content = self.files.get_media(fileId=file_id).execute()
        checksum = hashlib.md5(content, usedforsecurity=False).hexdigest()
        if checksum != found.get("md5Checksum") or len(content) != int(
            found.get("size", -1)
        ):
            raise SendFailed("The downloaded backup could not be verified.")
        with destination.open("xb") as output:
            output.write(content)

    def delete(self, file_id: str) -> None:
        self.files.delete(fileId=_drive_id(file_id)).execute()


@dataclass(frozen=True)
class DriveBackupResult:
    backup_log_id: int
    local_backup: Path
    encrypted_backup: Path
    file_id: str
    retention_candidates: tuple[DriveBackup, ...] = ()
    warning: str = ""


def _fingerprint(path: Path) -> str:
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def _finish_backup(
    session: Session, user: User, record: BackupLog, error: str = ""
) -> None:
    with unit_of_work(session):
        changed = session.execute(
            update(BackupLog)
            .where(BackupLog.id == record.id, BackupLog.status != "succeeded")
            .values(
                status="failed" if error else "succeeded",
                error=error,
                completed_at=local_now(),
            )
        )
        if changed.rowcount:
            action = (
                "Google Drive backup failed" if error else "Upload Google Drive backup"
            )
            activity.log(session, user, "backup", action, error or str(record.id))


def _failure_message(error: Exception) -> str:
    if isinstance(error, BusinessError):
        return error.message
    if isinstance(error, RefreshError):
        if error.retryable:
            return "Google Drive is temporarily unavailable. Try again later."
        return "Google access has expired or was revoked. Connect Google Drive again."
    if isinstance(error, HttpError):
        if error.resp.status == 401:
            return "Google access has expired. Connect Google Drive again."
        if error.resp.status == 404:
            return "That backup is no longer in Google Drive."
        if error.resp.status == 403:
            return "Google refused the upload. Check Drive storage space and account permissions."
        if error.resp.status in {429, 500, 502, 503, 504}:
            return "Google Drive is temporarily unavailable. Try again later."
    return "Google Drive backup failed. Check the connection and try again."


def _failed_backup(
    session: Session, user: User, record: BackupLog, error: Exception
) -> NoReturn:
    message = _failure_message(error)
    try:
        _finish_backup(session, user, record, message)
    except Exception:  # noqa: BLE001 - Audit failures must preserve the recoverable pending record.
        raise SendFailed(
            "Backup history could not be updated. The local backup is available."
        ) from None
    raise SendFailed(message + " The local backup is available.") from None


def _send_backup(
    session: Session,
    user: User,
    record: BackupLog,
    store: CredentialStore | None,
    oauth: GoogleOAuth | None,
) -> DriveBackupResult:
    encrypted = Path(record.encrypted_path)
    try:
        transport = DriveStorage(drive_client(session, user, store=store, oauth=oauth))
        if record.drive_file_id is None:
            with _private_oauth_logs():
                folder_id, file_id = transport.folder(), transport.reserve_id()
            with unit_of_work(session):
                changed = session.execute(
                    update(BackupLog)
                    .where(BackupLog.id == record.id, BackupLog.drive_file_id.is_(None))
                    .values(drive_folder_id=folder_id, drive_file_id=file_id)
                )
                if changed.rowcount:
                    activity.log(
                        session,
                        user,
                        "backup",
                        "Prepare Google Drive upload",
                        str(record.id),
                    )
            session.refresh(record)
        _administrator(session, user)
        # SDK debug output can include authorization headers on automatic refresh.
        with _private_oauth_logs():
            transport.upload(
                encrypted,
                record.drive_file_id,
                record.drive_folder_id,
                record.request_id,
            )
    except Exception as error:  # noqa: BLE001 - Sanitize external SDK/storage failures.
        _failed_backup(session, user, record, error)
    try:
        _finish_backup(session, user, record)
    except Exception:  # noqa: BLE001 - The reserved ID permits a safe retry after audit failure.
        raise SendFailed(
            "The upload completed but its history could not be saved. Retry this saved backup attempt."
        ) from None
    candidates = ()
    warning = ""
    try:
        with _private_oauth_logs():
            candidates = tuple(reminder.backups_to_delete(session, transport.backups()))
    except Exception:  # noqa: BLE001 - Retention lookup cannot undo a verified successful backup.
        warning = "Backup uploaded. Older backups could not be checked."
    return DriveBackupResult(
        record.id,
        Path(record.local_path),
        encrypted,
        record.drive_file_id,
        candidates,
        warning,
    )


def backup_to_drive(
    session: Session,
    user: User,
    password: str,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> DriveBackupResult:
    """Create a local snapshot, encrypt it and upload it with recoverable history.

    Run on the backup worker with its own session after saving screen changes.
    Both local artifacts are retained. Only succeeded rows count as backups.
    """
    with _LOCK:
        actor = _administrator(session, user)
        crypto.validate_password(password)
        snapshot = local.create_local_backup(session, actor)
        record = BackupLog(
            request_id=uuid4().hex,
            user_id=actor.id,
            local_path=str(snapshot),
            encrypted_path=str(snapshot.with_suffix(".zip.enc")),
        )
        with unit_of_work(session):
            session.add(record)
            activity.log(
                session, actor, "backup", "Start Google Drive backup", snapshot.name
            )
        try:
            encrypted = crypto.encrypt_backup(
                snapshot, Path(record.encrypted_path), password
            )
            digest = _fingerprint(encrypted)
            with unit_of_work(session):
                record.encrypted_sha256 = digest
                activity.log(
                    session,
                    actor,
                    "backup",
                    "Encrypt Google Drive backup",
                    str(record.id),
                )
        except Exception as error:  # noqa: BLE001 - Record encryption/file failures without sensitive text.
            _failed_backup(session, actor, record, error)
        return _send_backup(session, actor, record, store, oauth)


def retry_drive_backup(
    session: Session,
    user: User,
    backup_log_id: int,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> DriveBackupResult:
    """Retry the same encrypted artifact and reserved ID, using its original password."""
    with _LOCK:
        actor = _administrator(session, user)
        record = session.get(BackupLog, backup_log_id, populate_existing=True)
        if record is None:
            raise NotFound("The backup attempt was not found.")
        if record.status == "succeeded":
            return DriveBackupResult(
                record.id,
                Path(record.local_path),
                Path(record.encrypted_path),
                record.drive_file_id,
            )
        try:
            digest = _fingerprint(Path(record.encrypted_path))
        except OSError:
            raise InvalidInput(
                "The encrypted local file is unavailable. Create a new backup."
            ) from None
        if not record.encrypted_sha256 or digest != record.encrypted_sha256:
            raise InvalidInput(
                "The encrypted local file has changed. Create a new backup."
            )
        with unit_of_work(session):
            changed = session.execute(
                update(BackupLog)
                .where(BackupLog.id == record.id, BackupLog.status != "succeeded")
                .values(status="pending", error="", completed_at=None)
            )
            if changed.rowcount:
                activity.log(
                    session,
                    actor,
                    "backup",
                    "Retry Google Drive backup",
                    str(record.id),
                )
        session.refresh(record)
        if record.status == "succeeded":
            return DriveBackupResult(
                record.id,
                Path(record.local_path),
                Path(record.encrypted_path),
                record.drive_file_id,
            )
        return _send_backup(session, actor, record, store, oauth)


def delete_old_backups(
    session: Session,
    user: User,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> int:
    """Delete the oldest app-created Drive backups above the retention limit.

    Returns how many were deleted. Nothing is deleted unless at least one backup
    has succeeded, and only marked app-created files are ever listed (FR-BKP-08).
    Run on the backup worker after a successful upload.
    """
    with _LOCK:
        actor = _administrator(session, user)
        if reminder.last_drive_backup(session) is None:
            return 0
        deleted = 0
        try:
            with _private_oauth_logs():
                transport = DriveStorage(
                    drive_client(session, actor, store=store, oauth=oauth)
                )
                for old in reminder.backups_to_delete(session, transport.backups()):
                    transport.delete(old.file_id)
                    deleted += 1
        except Exception as error:  # noqa: BLE001 - Sanitize external SDK/storage failures.
            message = _failure_message(error)
            raise SendFailed(
                f"{message} {deleted} old backup(s) were removed before it stopped."
            ) from None
        finally:
            if deleted:
                with unit_of_work(session):
                    activity.log(
                        session,
                        actor,
                        "backup",
                        "Delete old Google Drive backups",
                        str(deleted),
                    )
        return deleted


def list_drive_backups(
    session: Session,
    user: User,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> list[DriveBackup]:
    """App-created backups in Drive, newest first, for the restore screen."""
    with _LOCK:
        actor = _administrator(session, user)
        try:
            with _private_oauth_logs():
                transport = DriveStorage(
                    drive_client(session, actor, store=store, oauth=oauth)
                )
                found = transport.backups()
        except Exception as error:  # noqa: BLE001 - Sanitize external SDK/storage failures.
            raise SendFailed(_failure_message(error)) from None
    return sorted(found, key=lambda item: item.created_at, reverse=True)


def restore_from_drive(
    session: Session,
    user: User,
    file_id: str,
    password: str,
    *,
    store: CredentialStore | None = None,
    oauth: GoogleOAuth | None = None,
) -> local.RestoreResult:
    """Download one Drive backup, decrypt it and restore it (FR-BKP-07).

    Call with other screens closed, like `local.restore_local_backup`, which does
    the replacement after taking its safety copy. A wrong password or damaged
    file is refused before the current database is touched.
    """
    with _LOCK:
        actor = _administrator(session, user)
        crypto.validate_password(password)
        folder = settings.get_path(session, "backup_folder")
        if folder is None:
            raise InvalidInput("Choose a backup folder in Settings.")
        try:
            folder.mkdir(parents=True, exist_ok=True)
            work = TemporaryDirectory(
                prefix=".billing-drive-restore-",
                dir=folder,
                ignore_cleanup_errors=True,
            )
        except OSError:
            raise InvalidInput(
                "The backup folder cannot be used. Check it and the free disk space."
            ) from None
        with work:
            encrypted = Path(work.name) / "download.enc"
            try:
                with _private_oauth_logs():
                    transport = DriveStorage(
                        drive_client(session, actor, store=store, oauth=oauth)
                    )
                    transport.download(file_id, encrypted)
            except BusinessError:
                raise
            except Exception as error:  # noqa: BLE001 - Sanitize external SDK/storage failures.
                raise SendFailed(_failure_message(error)) from None
            database = crypto.decrypt_backup(
                encrypted, Path(work.name) / "google-drive-backup.db", password
            )
            return local.restore_local_backup(session, actor, database)
