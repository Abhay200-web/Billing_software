"""Password hashing with PBKDF2-HMAC-SHA256 (FR-SEC-03, decision D14).

A stored hash looks like ``pbkdf2_sha256$600000$<salt>$<digest>``. It keeps the
method and the round count, so the count can be raised later: older hashes are
upgraded at the user's next successful login (see ``needs_rehash``).
The legacy shift cipher is not used.
"""

import base64
import hashlib
import hmac
import secrets

from pharmacy.common.errors import InvalidInput

ALGORITHM = "pbkdf2_sha256"
PRODUCTION_ITERATIONS = 600_000  # OWASP recommendation for PBKDF2-HMAC-SHA256
ITERATIONS = PRODUCTION_ITERATIONS  # tests lower this to stay fast
SALT_BYTES = 16
MIN_LENGTH = 6  # decision D14


def validate_new_password(password: str) -> None:
    """Refuse a password that is too short (D14)."""
    if len(password) < MIN_LENGTH:
        raise InvalidInput(f"The password must have at least {MIN_LENGTH} characters.")


def hash_password(password: str, iterations: int | None = None) -> str:
    """Return a salted hash of the password, safe to store."""
    rounds = ITERATIONS if iterations is None else iterations
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(password, salt, rounds)
    return f"{ALGORITHM}${rounds}${_encode(salt)}${_encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Check a password against a stored hash. Never raises on a bad hash."""
    parsed = _parse(stored_hash)
    if parsed is None:
        return False
    rounds, salt, expected = parsed
    return hmac.compare_digest(_derive(password, salt, rounds), expected)


def needs_rehash(stored_hash: str) -> bool:
    """True when the hash is weaker than the current setting."""
    parsed = _parse(stored_hash)
    return parsed is None or parsed[0] < ITERATIONS


def _derive(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)


def _parse(stored_hash: str) -> tuple[int, bytes, bytes] | None:
    try:
        algorithm, rounds, salt, digest = stored_hash.split("$")
        if algorithm != ALGORITHM:
            return None
        return int(rounds), _decode(salt), _decode(digest)
    except ValueError:
        return None


def _encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _decode(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)
