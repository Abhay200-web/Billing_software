"""Versioned ZIP/AES-256-GCM backup format for WP14-B6 and Drive restore.

Version 1 is header || ciphertext || 16-byte GCM tag. The authenticated header
uses !8sBI16s12s for magic, version, PBKDF2 iterations, random salt and nonce.
PBKDF2-HMAC-SHA256 derives the 32-byte key from the exact UTF-8 password.
The encrypted ZIP contains exactly one member named billing.db.
"""

import shutil
from pathlib import Path
from secrets import token_bytes
from struct import Struct
from tempfile import TemporaryDirectory, TemporaryFile
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from pharmacy.common.errors import InvalidInput

MAGIC = b"BILLBKUP"
VERSION = 1
ITERATIONS = 1_200_000
HEADER = Struct("!8sBI16s12s")
TAG_SIZE = 16
CHUNK_SIZE = 1024 * 1024
ARCHIVE_MEMBER = "billing.db"


def validate_password(password: str) -> None:
    if not isinstance(password, str) or not password.strip():
        raise InvalidInput("Enter a password for the encrypted backup.")
    try:
        password.encode("utf-8")
    except UnicodeError:
        raise InvalidInput(
            "Enter a backup password with valid text characters."
        ) from None


def _key(password: str, salt: bytes) -> bytes:
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS
    ).derive(password.encode("utf-8"))


def _destination(source: Path, destination: Path) -> tuple[Path, Path]:
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or destination.exists():
        raise InvalidInput("Choose a new destination file for the backup.")
    return source, destination


def encrypt_backup(source: Path, destination: Path, password: str) -> Path:
    """ZIP a completed local snapshot and publish its encrypted copy.

    Work is streamed through private temporary files beside the destination.
    A failed operation removes its temporary files and preserves the snapshot.
    """
    validate_password(password)
    source, destination = _destination(source, destination)
    salt, nonce = token_bytes(16), token_bytes(12)
    header = HEADER.pack(MAGIC, VERSION, ITERATIONS, salt, nonce)
    encryptor = Cipher(
        algorithms.AES(_key(password, salt)), modes.GCM(nonce)
    ).encryptor()
    encryptor.authenticate_additional_data(header)
    try:
        if not source.is_file():
            raise InvalidInput(
                "The backup could not be encrypted. Choose a local backup file."
            )
        with TemporaryFile(dir=destination.parent) as archive:
            with ZipFile(
                archive, "w", compression=ZIP_DEFLATED, allowZip64=True
            ) as zipped:
                zipped.write(source, ARCHIVE_MEMBER)
            archive.seek(0)
            with TemporaryDirectory(
                prefix=".billing-encrypt-", dir=destination.parent
            ) as work:
                candidate = Path(work) / "encrypted"
                with candidate.open("wb") as output:
                    output.write(header)
                    while chunk := archive.read(CHUNK_SIZE):
                        output.write(encryptor.update(chunk))
                    output.write(encryptor.finalize())
                    output.write(encryptor.tag)
                # rename refuses an existing destination on Windows.
                candidate.rename(destination)
        return destination
    except (OSError, ValueError, BadZipFile):
        raise InvalidInput(
            "The backup could not be encrypted. Check disk space and the backup folder."
        ) from None


def _decrypt(source: BinaryIO, archive: BinaryIO, password: str) -> None:
    header = source.read(HEADER.size)
    if len(header) != HEADER.size:
        raise InvalidInput("The encrypted backup is incomplete.")
    magic, version, iterations, salt, nonce = HEADER.unpack(header)
    if (magic, version, iterations) != (MAGIC, VERSION, ITERATIONS):
        raise InvalidInput("This encrypted backup format is not supported.")
    source.seek(0, 2)
    size = source.tell() - HEADER.size - TAG_SIZE
    if size < 0:
        raise InvalidInput("The encrypted backup is incomplete.")
    source.seek(-TAG_SIZE, 2)
    tag = source.read(TAG_SIZE)
    source.seek(HEADER.size)
    decryptor = Cipher(
        algorithms.AES(_key(password, salt)), modes.GCM(nonce, tag)
    ).decryptor()
    decryptor.authenticate_additional_data(header)
    remaining = size
    while remaining:
        chunk = source.read(min(CHUNK_SIZE, remaining))
        if not chunk:
            raise InvalidInput("The encrypted backup is incomplete.")
        archive.write(decryptor.update(chunk))
        remaining -= len(chunk)
    archive.write(decryptor.finalize())
    archive.seek(0)


def decrypt_backup(source: Path, destination: Path, password: str) -> Path:
    """Authenticate the whole file, then publish the original database bytes.

    Used by round-trip checks and WP14-B8. Restoring into the running database
    uses the existing local-restore service after this function succeeds.
    """
    validate_password(password)
    source, destination = _destination(source, destination)
    try:
        with (
            source.open("rb") as encrypted,
            TemporaryFile(dir=destination.parent) as archive,
        ):
            _decrypt(encrypted, archive, password)
            with ZipFile(archive) as zipped:
                members = zipped.infolist()
                if len(members) != 1 or members[0].filename != ARCHIVE_MEMBER:
                    raise InvalidInput(
                        "The backup archive does not contain the expected database."
                    )
                with TemporaryDirectory(
                    prefix=".billing-decrypt-", dir=destination.parent
                ) as work:
                    candidate = Path(work) / ARCHIVE_MEMBER
                    with (
                        zipped.open(members[0]) as database,
                        candidate.open("wb") as output,
                    ):
                        shutil.copyfileobj(database, output, CHUNK_SIZE)
                    candidate.rename(destination)
        return destination
    except InvalidTag:
        raise InvalidInput(
            "The backup password is wrong or the encrypted file is damaged."
        ) from None
    except (
        OSError,
        ValueError,
        BadZipFile,
        EOFError,
        RuntimeError,
        NotImplementedError,
    ):
        raise InvalidInput(
            "The encrypted backup could not be opened. Check the file and available disk space."
        ) from None
