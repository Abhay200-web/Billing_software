"""Authenticated streamed backup round trips and failure preservation."""

import os
from io import BytesIO
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from pharmacy.common.errors import InvalidInput
from pharmacy.services.backup import crypto

PASSWORD = " sample backup password ☕ "


@pytest.mark.parametrize(
    "data",
    [b"", b"SQLite sample data\0" * 1000, os.urandom(2 * crypto.CHUNK_SIZE + 17)],
)
def test_round_trip_original_bytes(tmp_path, data):
    source, encrypted, restored = (
        tmp_path / name for name in ("local.db", "backup.enc", "restored.db")
    )
    source.write_bytes(data)
    assert crypto.encrypt_backup(source, encrypted, PASSWORD) == encrypted
    assert encrypted.read_bytes().startswith(crypto.MAGIC)
    assert encrypted.read_bytes() != data
    assert PASSWORD.encode() not in encrypted.read_bytes()
    assert crypto.decrypt_backup(encrypted, restored, PASSWORD) == restored
    assert restored.read_bytes() == source.read_bytes() == data
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "backup.enc",
        "local.db",
        "restored.db",
    ]


def test_random_salt_and_nonce_each_time(tmp_path):
    source = tmp_path / "local.db"
    source.write_bytes(b"same snapshot")
    first = crypto.encrypt_backup(source, tmp_path / "one.enc", PASSWORD)
    second = crypto.encrypt_backup(source, tmp_path / "two.enc", PASSWORD)
    one, two = (
        crypto.HEADER.unpack(path.read_bytes()[: crypto.HEADER.size])
        for path in (first, second)
    )
    assert one[:3] == two[:3] == (crypto.MAGIC, crypto.VERSION, 1_200_000)
    assert one[3] != two[3]
    assert one[4] != two[4]


@pytest.mark.parametrize("password", ["", "   ", None])
def test_blank_password_rejected_without_output(tmp_path, password):
    with pytest.raises(InvalidInput, match="Enter a password"):
        crypto.encrypt_backup(tmp_path / "source.db", tmp_path / "backup.enc", password)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def encrypted(tmp_path):
    source = tmp_path / "local.db"
    source.write_bytes(b"database-secret-content" * 100)
    return crypto.encrypt_backup(source, tmp_path / "backup.enc", PASSWORD)


def test_wrong_password_preserves_source_and_has_no_output(encrypted, tmp_path):
    original = encrypted.read_bytes()
    with pytest.raises(InvalidInput, match="password is wrong"):
        crypto.decrypt_backup(encrypted, tmp_path / "restored.db", PASSWORD.strip())
    assert encrypted.read_bytes() == original
    assert not (tmp_path / "restored.db").exists()
    assert not list(tmp_path.glob(".billing-*"))


@pytest.mark.parametrize("offset", [0, 8, 9, 13, 29, crypto.HEADER.size, -1])
def test_header_ciphertext_and_tag_tampering_rejected(encrypted, tmp_path, offset):
    content = bytearray(encrypted.read_bytes())
    content[offset] ^= 1
    encrypted.write_bytes(content)
    with pytest.raises(InvalidInput):
        crypto.decrypt_backup(encrypted, tmp_path / "restored.db", PASSWORD)
    assert not (tmp_path / "restored.db").exists()
    assert not list(tmp_path.glob(".billing-*"))


@pytest.mark.parametrize(
    "size", [0, 7, crypto.HEADER.size - 1, crypto.HEADER.size, crypto.HEADER.size + 15]
)
def test_truncated_files_are_refused(encrypted, tmp_path, size):
    encrypted.write_bytes(encrypted.read_bytes()[:size])
    with pytest.raises(InvalidInput, match="incomplete"):
        crypto.decrypt_backup(encrypted, tmp_path / "restored.db", PASSWORD)
    assert not (tmp_path / "restored.db").exists()


@pytest.mark.parametrize("operation", [crypto.encrypt_backup, crypto.decrypt_backup])
def test_existing_destination_and_same_file_are_preserved(
    encrypted, tmp_path, operation
):
    target = tmp_path / "existing.db"
    target.write_bytes(b"preserve me")
    for destination in (target, encrypted):
        original = destination.read_bytes()
        with pytest.raises(InvalidInput, match="new destination"):
            operation(encrypted, destination, PASSWORD)
        assert destination.read_bytes() == original


@pytest.mark.parametrize(
    "members", [["../billing.db"], ["other.db"], ["billing.db", "extra.txt"]]
)
def test_authenticated_archive_rejects_unexpected_members(tmp_path, members):
    archive = BytesIO()
    with ZipFile(archive, "w") as zipped:
        for name in members:
            zipped.writestr(name, b"data")
    salt, nonce = os.urandom(16), os.urandom(12)
    header = crypto.HEADER.pack(
        crypto.MAGIC, crypto.VERSION, crypto.ITERATIONS, salt, nonce
    )
    encrypted = tmp_path / "backup.enc"
    encrypted.write_bytes(
        header
        + AESGCM(crypto._key(PASSWORD, salt)).encrypt(nonce, archive.getvalue(), header)
    )
    with pytest.raises(InvalidInput, match="expected database"):
        crypto.decrypt_backup(encrypted, tmp_path / "restored.db", PASSWORD)
    assert not (tmp_path / "restored.db").exists()


def test_encryption_read_failure_cleans_temporary_files(tmp_path):
    with pytest.raises(InvalidInput, match="could not be encrypted"):
        crypto.encrypt_backup(
            tmp_path / "missing.db", tmp_path / "backup.enc", PASSWORD
        )
    assert list(tmp_path.iterdir()) == []


def test_directory_cannot_be_encrypted_as_a_database(tmp_path):
    source = tmp_path / "folder"
    source.mkdir()
    with pytest.raises(InvalidInput, match="Choose a local backup file"):
        crypto.encrypt_backup(source, tmp_path / "backup.enc", PASSWORD)
    assert list(tmp_path.iterdir()) == [source]


def test_invalid_unicode_password_is_a_plain_error_without_output(tmp_path):
    with pytest.raises(InvalidInput, match="valid text characters"):
        crypto.encrypt_backup(
            tmp_path / "source.db", tmp_path / "backup.enc", "private\ud800password"
        )
    assert list(tmp_path.iterdir()) == []


def test_encryption_write_failure_removes_partial_output(tmp_path, monkeypatch):
    source = tmp_path / "local.db"
    source.write_bytes(b"preserve database")
    cipher = Mock()
    cipher.encryptor.return_value.update.side_effect = OSError("disk full")
    monkeypatch.setattr(crypto, "Cipher", Mock(return_value=cipher))
    with pytest.raises(InvalidInput, match="could not be encrypted"):
        crypto.encrypt_backup(source, tmp_path / "backup.enc", PASSWORD)
    assert source.read_bytes() == b"preserve database"
    assert list(tmp_path.iterdir()) == [source]


def test_decryption_write_failure_removes_partial_output(
    encrypted, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        crypto.shutil, "copyfileobj", Mock(side_effect=OSError("disk full"))
    )
    with pytest.raises(InvalidInput, match="could not be opened"):
        crypto.decrypt_backup(encrypted, tmp_path / "restored.db", PASSWORD)
    assert not (tmp_path / "restored.db").exists()
    assert not list(tmp_path.glob(".billing-*"))
