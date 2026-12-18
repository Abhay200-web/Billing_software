"""Offline Google/vault substitutes shared by Drive backup tests."""

from datetime import UTC, datetime, timedelta

from google.oauth2.credentials import Credentials

from pharmacy.services.backup.gdrive import DRIVE_SCOPE


def credentials(*, expired=False, scopes=None, refresh_token="test-refresh-secret"):
    expiry = datetime.now(UTC).replace(tzinfo=None)
    expiry += timedelta(hours=-1 if expired else 1)
    return Credentials(
        token="test-access-secret",
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id="test-desktop-client",
        client_secret="test-client-secret",
        scopes=[DRIVE_SCOPE] if scopes is None else scopes,
        expiry=expiry,
    )


class FakeCredentialStore:
    def __init__(self):
        self.values = {}
        self.failure = None

    def get_password(self, service, username):
        if self.failure == "read":
            raise RuntimeError("test-refresh-secret")
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        if self.failure == "write":
            raise RuntimeError("test-refresh-secret")
        self.values[service, username] = password

    def delete_password(self, service, username):
        if self.failure == "delete":
            raise RuntimeError("test-refresh-secret")
        self.values.pop((service, username), None)


class FakeGoogleOAuth:
    def __init__(self, result=None):
        self.result = result if result is not None else credentials()
        self.authorizations = 0
        self.refreshes = 0
        self.failure = None
        self.resource = object()

    def authorize(self, config):
        self.authorizations += 1
        if self.failure:
            raise self.failure
        return self.result

    def refresh(self, saved):
        self.refreshes += 1
        if self.failure:
            raise self.failure
        saved.token = "test-refreshed-secret"
        saved.expiry = credentials().expiry

    def client(self, saved):
        return self.resource
