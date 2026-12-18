"""Offline Google/vault substitutes shared by Drive backup tests."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import md5

from google.oauth2.credentials import Credentials
from googleapiclient.errors import HttpError
from httplib2 import Response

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


class FakeRequest:
    def __init__(self, action):
        self.action = action

    def execute(self):
        return self.action()

    def next_chunk(self, num_retries):
        assert num_retries == 2
        return None, self.action()


def http_error(status):
    return HttpError(
        Response({"status": str(status)}), b'{"error":{"message":"test-token-secret"}}'
    )


class FakeDrive:
    """In-memory Drive v3 files resource, including uncertain upload outcomes."""

    def __init__(self):
        self.items = {}
        self.content = {}
        self.upload_error = None
        self.get_error = None
        self.list_error = None
        self.lose_upload_response = False
        self.corrupt_upload = False
        self.calls = []
        self.sequence = 0
        self.list_pages = None
        self.delete_error = None

    def files(self):
        return self

    def generateIds(self, **kwargs):
        self.calls.append(("generateIds", kwargs))
        self.sequence += 1
        return FakeRequest(lambda: {"ids": [f"backup-{self.sequence}"]})

    def list(self, **kwargs):
        self.calls.append(("list", kwargs))

        def execute():
            if "folder" in kwargs["q"]:
                items = [
                    item
                    for item in self.items.values()
                    if item.get("mimeType") == "application/vnd.google-apps.folder"
                ]
                return {"files": deepcopy(items)}
            if self.list_error:
                raise self.list_error
            if self.list_pages is not None:
                index = int(kwargs.get("pageToken") or 0)
                return deepcopy(self.list_pages[index])
            return {"files": deepcopy(list(self.items.values()))}

        return FakeRequest(execute)

    def create(self, **kwargs):
        self.calls.append(("create", kwargs))
        body = kwargs["body"]

        def execute():
            if "media_body" not in kwargs:
                self.items["folder-1"] = {**deepcopy(body), "id": "folder-1"}
                return {"id": "folder-1"}
            if self.upload_error:
                raise self.upload_error
            file_id = body["id"]
            if file_id in self.items:
                raise http_error(409)
            media = kwargs["media_body"]
            content = media.getbytes(0, media.size())
            item = {
                **deepcopy(body),
                "id": file_id,
                "size": str(len(content)),
                "md5Checksum": md5(content, usedforsecurity=False).hexdigest(),
                "createdTime": "2026-12-18T10:00:00Z",
            }
            if self.corrupt_upload:
                item["md5Checksum"] = "wrong"
            self.items[file_id], self.content[file_id] = item, content
            if self.lose_upload_response:
                raise OSError("test-token-secret")
            return deepcopy(item)

        return FakeRequest(execute)

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))

        def execute():
            if self.get_error:
                raise self.get_error
            if kwargs["fileId"] not in self.items:
                raise http_error(404)
            return deepcopy(self.items[kwargs["fileId"]])

        return FakeRequest(execute)

    def delete(self, **kwargs):
        self.calls.append(("delete", kwargs))

        def execute():
            if self.delete_error:
                raise self.delete_error
            self.items.pop(kwargs["fileId"], None)
            self.content.pop(kwargs["fileId"], None)

        return FakeRequest(execute)

    def get_media(self, **kwargs):
        self.calls.append(("get_media", kwargs))

        def execute():
            if self.get_error:
                raise self.get_error
            if kwargs["fileId"] not in self.content:
                raise http_error(404)
            return self.content[kwargs["fileId"]]

        return FakeRequest(execute)
