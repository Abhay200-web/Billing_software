"""Drive connection acceptance checks without Google calls or a real vault."""

import json
import logging
from unittest.mock import Mock

import pytest
from google.auth.exceptions import RefreshError, TransportError
from sqlalchemy import delete, select, update

from pharmacy.common.errors import InvalidInput, NotAllowed, SendFailed
from pharmacy.db.models.security import ActivityLog, User
from pharmacy.services.backup import gdrive
from tests.backup.fakes import FakeCredentialStore, FakeGoogleOAuth, credentials


@pytest.fixture(autouse=True)
def no_live_google_or_vault(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Tests must use fake Google clients and credential storage")

    monkeypatch.setattr(gdrive.InstalledAppFlow, "from_client_config", forbidden)
    monkeypatch.setattr(gdrive.Credentials, "refresh", forbidden)
    monkeypatch.setattr(gdrive, "build", forbidden)
    monkeypatch.setattr("keyring.backends.Windows.WinVaultKeyring", forbidden)


@pytest.fixture
def admin(migrated_session):
    user = User(username="backup-admin", password_hash="fake", is_administrator=True)
    migrated_session.add(user)
    migrated_session.commit()
    return user


@pytest.fixture
def client_file(tmp_path):
    path = tmp_path / "desktop.json"
    path.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "test-desktop-client",
                    "client_secret": "test-client-secret",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def store():
    return FakeCredentialStore()


@pytest.fixture
def oauth():
    return FakeGoogleOAuth()


def save(store, value):
    store.set_password(gdrive.KEYRING_SERVICE, gdrive.KEYRING_ACCOUNT, value)


def saved(store):
    return store.get_password(gdrive.KEYRING_SERVICE, gdrive.KEYRING_ACCOUNT)


def actions(session):
    return list(session.scalars(select(ActivityLog.action).order_by(ActivityLog.id)))


def test_connect_restart_and_disconnect(
    migrated_session, admin, client_file, store, oauth
):
    session = migrated_session
    assert not gdrive.is_connected(session, admin, store=store)
    assert (
        gdrive.connect_drive(session, admin, client_file, store=store, oauth=oauth)
        is oauth.resource
    )
    assert gdrive.is_connected(session, admin, store=store)
    assert json.loads(saved(store))["refresh_token"] == "test-refresh-secret"
    # A new session and adapter have no in-memory knowledge of the connection.
    with type(session)(session.bind) as restarted:
        next_oauth = FakeGoogleOAuth()
        assert (
            gdrive.drive_client(restarted, admin, store=store, oauth=next_oauth)
            is next_oauth.resource
        )
        assert next_oauth.authorizations == next_oauth.refreshes == 0
        gdrive.disconnect_drive(restarted, admin, store=store)
        gdrive.disconnect_drive(restarted, admin, store=store)
    assert saved(store) is None
    assert actions(session) == ["Connect Google Drive", "Disconnect Google Drive"]
    with pytest.raises(NotAllowed, match="Connect Google Drive"):
        gdrive.drive_client(session, admin, store=store, oauth=oauth)


def test_expired_token_refresh_is_persisted(migrated_session, admin, store, oauth):
    save(store, credentials(expired=True).to_json())
    gdrive.drive_client(migrated_session, admin, store=store, oauth=oauth)
    assert oauth.refreshes == 1
    assert oauth.authorizations == 0
    assert json.loads(saved(store))["token"] == "test-refreshed-secret"
    assert actions(migrated_session) == ["Refresh Google Drive connection"]


@pytest.mark.parametrize(
    "failure, message",
    [
        (RefreshError("test-refresh-secret"), "expired or was revoked"),
        (
            RefreshError("test-refresh-secret", retryable=True),
            "temporarily unavailable",
        ),
        (TransportError("test-refresh-secret"), "Check the connection"),
    ],
)
def test_refresh_failure_preserves_saved_connection(
    migrated_session, admin, store, oauth, failure, message
):
    original = credentials(expired=True).to_json()
    save(store, original)
    oauth.failure = failure
    with pytest.raises(SendFailed, match=message) as caught:
        gdrive.drive_client(migrated_session, admin, store=store, oauth=oauth)
    assert "test-refresh-secret" not in str(caught.value)
    assert caught.value.__suppress_context__
    assert saved(store) == original
    assert actions(migrated_session) == []


@pytest.mark.parametrize("operation", ["connect", "reconnect", "disconnect", "status"])
@pytest.mark.parametrize("flag", ["is_administrator", "is_active", "is_locked"])
def test_all_operations_recheck_admin(
    migrated_session, admin, client_file, store, oauth, operation, flag
):
    session = migrated_session
    actor_id = admin.id
    # Change through another connection, leaving the session's cached user stale.
    with session.bind.begin() as connection:
        connection.execute(
            update(User).where(User.id == actor_id).values({flag: flag == "is_locked"})
        )
    functions = {
        "connect": lambda: gdrive.connect_drive(
            session, admin, client_file, store=store, oauth=oauth
        ),
        "reconnect": lambda: gdrive.drive_client(
            session, admin, store=store, oauth=oauth
        ),
        "disconnect": lambda: gdrive.disconnect_drive(session, admin, store=store),
        "status": lambda: gdrive.is_connected(session, admin, store=store),
    }
    with pytest.raises(NotAllowed):
        functions[operation]()
    assert store.values == {}
    assert oauth.authorizations == oauth.refreshes == 0


@pytest.mark.parametrize(
    "text",
    [
        "bad json",
        "[]",
        "{}",
        '{"web": {}}',
        '{"installed": {"client_id": "x", "client_secret": "x", "auth_uri": "https://untrusted.invalid", "token_uri": "https://oauth2.googleapis.com/token"}}',
    ],
)
def test_bad_client_file_has_no_side_effects(
    migrated_session, admin, client_file, store, oauth, text
):
    client_file.write_text(text, encoding="utf-8")
    with pytest.raises(InvalidInput, match="Desktop app"):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
    assert store.values == {}
    assert oauth.authorizations == 0


def test_missing_client_file(migrated_session, admin, client_file, store, oauth):
    client_file.unlink()
    with pytest.raises(InvalidInput):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )


def test_mixed_config_uses_only_validated_desktop_entry(client_file):
    config = json.loads(client_file.read_text())
    config["web"] = {"auth_uri": "https://untrusted.invalid"}
    client_file.write_text(json.dumps(config), encoding="utf-8")
    assert gdrive._client_config(client_file) == {"installed": config["installed"]}


@pytest.mark.parametrize("text", ["{}", "null", "[]", "not json"])
def test_corrupt_saved_connection(migrated_session, admin, store, oauth, text):
    save(store, text)
    with pytest.raises(InvalidInput, match="Connect Google Drive again"):
        gdrive.drive_client(migrated_session, admin, store=store, oauth=oauth)
    assert oauth.authorizations == oauth.refreshes == 0


@pytest.mark.parametrize(
    "bad_credentials",
    [
        credentials(refresh_token=None),
        credentials(scopes=[]),
        credentials(scopes=["https://www.googleapis.com/auth/drive"]),
        credentials(scopes=[gdrive.DRIVE_SCOPE, "openid"]),
        credentials(expired=True),
    ],
)
def test_incomplete_or_overbroad_authorization_is_rejected(
    migrated_session, admin, client_file, store, bad_credentials
):
    save(store, "previous-connection")
    with pytest.raises(InvalidInput):
        gdrive.connect_drive(
            migrated_session,
            admin,
            client_file,
            store=store,
            oauth=FakeGoogleOAuth(bad_credentials),
        )
    assert saved(store) == "previous-connection"


def test_failed_signin_keeps_existing_connection(
    migrated_session, admin, client_file, store, oauth, caplog
):
    save(store, "previous-connection")
    oauth.failure = RuntimeError("test-client-secret")
    with pytest.raises(SendFailed, match="sign-in failed") as caught:
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
    assert "test-client-secret" not in str(caught.value) + caplog.text
    assert saved(store) == "previous-connection"
    assert actions(migrated_session) == []


@pytest.mark.parametrize("failure", ["read", "write", "delete"])
def test_vault_failure_is_plain_and_preserves_connection(
    migrated_session, admin, client_file, store, oauth, failure
):
    save(store, "previous-connection")
    store.failure = failure
    with pytest.raises(SendFailed, match="Windows could not") as caught:
        if failure == "delete":
            gdrive.disconnect_drive(migrated_session, admin, store=store)
        else:
            gdrive.connect_drive(
                migrated_session, admin, client_file, store=store, oauth=oauth
            )
    store.failure = None
    assert "test-refresh-secret" not in str(caught.value)
    assert saved(store) == "previous-connection"
    assert actions(migrated_session) == []


@pytest.mark.parametrize("operation", ["connect", "disconnect", "refresh"])
def test_audit_failure_restores_vault(
    migrated_session, admin, client_file, store, oauth, monkeypatch, operation
):
    original = credentials(expired=True).to_json()
    save(store, original)
    monkeypatch.setattr(
        gdrive.activity, "log", Mock(side_effect=RuntimeError("audit unavailable"))
    )
    with pytest.raises(RuntimeError, match="audit unavailable"):
        if operation == "connect":
            gdrive.connect_drive(
                migrated_session, admin, client_file, store=store, oauth=oauth
            )
        elif operation == "disconnect":
            gdrive.disconnect_drive(migrated_session, admin, store=store)
        else:
            gdrive.drive_client(migrated_session, admin, store=store, oauth=oauth)
    assert saved(store) == original
    assert actions(migrated_session) == []


def test_deleted_cached_administrator_is_refused(migrated_session, admin, store):
    actor_id = admin.id
    with migrated_session.bind.begin() as connection:
        connection.execute(delete(User).where(User.id == actor_id))
    with pytest.raises(NotAllowed):
        gdrive.is_connected(migrated_session, admin, store=store)


def test_pending_changes_are_not_committed(migrated_session, admin, store):
    admin.username = "pending-name"
    with pytest.raises(InvalidInput, match="pending changes"):
        gdrive.disconnect_drive(migrated_session, admin, store=store)
    assert migrated_session.is_modified(admin)


def test_tokens_are_absent_from_audit_and_logs(
    migrated_session, admin, client_file, store, oauth, caplog
):
    with caplog.at_level(logging.DEBUG):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
        gdrive.disconnect_drive(migrated_session, admin, store=store)
    entries = list(migrated_session.scalars(select(ActivityLog)))
    text = caplog.text + repr([(row.action, row.details) for row in entries])
    for secret in ("test-client-secret", "test-refresh-secret", "test-access-secret"):
        assert secret not in text


def test_sdk_flow_uses_pkce_loopback_and_only_file_scope(
    monkeypatch, client_file, caplog, capsys
):
    result = credentials()
    sdk_logger = logging.getLogger("google_auth_oauthlib.flow")
    previous_level = sdk_logger.level

    def authorize(**kwargs):
        sdk_logger.info("callback?code=test-code-secret")
        logging.getLogger("oauthlib.oauth2").debug("test-refresh-secret")
        assert kwargs["host"] == kwargs["bind_addr"] == "127.0.0.1"
        assert kwargs["port"] == 0
        assert kwargs["timeout_seconds"] == 180
        assert kwargs["authorization_prompt_message"] == ""
        assert kwargs["open_browser"]
        assert kwargs["access_type"] == "offline"
        assert kwargs["prompt"] == "consent select_account"
        return result

    factory = Mock(return_value=Mock(run_local_server=authorize))
    monkeypatch.setattr(gdrive.InstalledAppFlow, "from_client_config", factory)
    with caplog.at_level(logging.DEBUG):
        assert (
            gdrive.GoogleOAuth().authorize(json.loads(client_file.read_text()))
            is result
        )
    assert factory.call_args.kwargs == {
        "scopes": [gdrive.DRIVE_SCOPE],
        "autogenerate_code_verifier": True,
    }
    assert sdk_logger.level == previous_level
    assert "test-code-secret" not in caplog.text
    assert "test-refresh-secret" not in caplog.text
    assert capsys.readouterr().out == ""


def test_sdk_refresh_and_static_discovery(monkeypatch):
    token = credentials(expired=True)
    refresh = Mock()
    monkeypatch.setattr(token, "refresh", refresh)
    request = Mock()
    monkeypatch.setattr(gdrive, "Request", Mock(return_value=request))
    builder = Mock()
    monkeypatch.setattr(gdrive, "build", builder)
    adapter = gdrive.GoogleOAuth()
    adapter.refresh(token)
    refresh.assert_called_once_with(request)
    assert adapter.client(token) is builder.return_value
    builder.assert_called_once()
    assert builder.call_args.args == ("drive", "v3")
    options = builder.call_args.kwargs
    assert options["http"].credentials is token
    assert options["http"].http.timeout == 60
    assert options["cache_discovery"] is False
    assert options["static_discovery"] is True


def test_sdk_refresh_suppresses_secret_logs_and_restores_logging_on_error(
    monkeypatch, caplog
):
    token = credentials(expired=True)
    logger = logging.getLogger("google.auth.transport.requests")
    previous_level = logger.level

    def refresh(request):
        logger.debug("test-refresh-secret")
        raise RefreshError("test-refresh-secret")

    monkeypatch.setattr(token, "refresh", refresh)
    with caplog.at_level(logging.DEBUG), pytest.raises(RefreshError):
        gdrive.GoogleOAuth().refresh(token)
    assert "test-refresh-secret" not in caplog.text
    assert logger.level == previous_level


def test_default_storage_explicitly_selects_windows_vault(monkeypatch):
    vault = FakeCredentialStore()
    monkeypatch.setattr(gdrive.sys, "platform", "win32")
    factory = Mock(return_value=vault)
    monkeypatch.setattr("keyring.backends.Windows.WinVaultKeyring", factory)
    assert gdrive._store(None) is vault
    factory.assert_called_once_with()
    monkeypatch.setattr(gdrive.sys, "platform", "linux")
    with pytest.raises(SendFailed, match="Windows Credential Manager"):
        gdrive._store(None)


def test_permission_removed_during_signin(
    migrated_session, admin, client_file, store, oauth, monkeypatch
):
    actor_id = admin.id

    def authorize(config):
        with migrated_session.bind.begin() as connection:
            connection.execute(
                update(User).where(User.id == actor_id).values(is_administrator=False)
            )
        return credentials()

    monkeypatch.setattr(oauth, "authorize", authorize)
    with pytest.raises(NotAllowed):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
    assert store.values == {}


def test_overbroad_saved_scope_is_rejected_before_refresh(
    migrated_session, admin, store, oauth
):
    original = credentials(
        expired=True, scopes=["https://www.googleapis.com/auth/drive"]
    ).to_json()
    save(store, original)
    with pytest.raises(InvalidInput, match="file-only access"):
        gdrive.drive_client(migrated_session, admin, store=store, oauth=oauth)
    assert oauth.refreshes == 0
    assert saved(store) == original


def test_broader_grant_is_rejected(migrated_session, admin, client_file, store, oauth):
    oauth.result._granted_scopes = [gdrive.DRIVE_SCOPE, "openid"]
    with pytest.raises(InvalidInput):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
    assert store.values == {}


def test_database_commit_failure_removes_new_credentials(
    migrated_session, admin, client_file, store, oauth, monkeypatch
):
    monkeypatch.setattr(
        migrated_session, "commit", Mock(side_effect=RuntimeError("commit failed"))
    )
    with pytest.raises(RuntimeError, match="commit failed"):
        gdrive.connect_drive(
            migrated_session, admin, client_file, store=store, oauth=oauth
        )
    assert store.values == {}
    assert actions(migrated_session) == []
