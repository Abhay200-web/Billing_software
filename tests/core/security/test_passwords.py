"""WP01-B2: password hashing (FR-SEC-03) and length rule (D14)."""

import pytest

from pharmacy.common.errors import InvalidInput
from pharmacy.services.security import passwords
from pharmacy.services.security.passwords import (
    hash_password,
    needs_rehash,
    validate_new_password,
    verify_password,
)


def test_correct_password_passes():
    assert verify_password("secret1", hash_password("secret1"))


def test_wrong_password_fails():
    assert not verify_password("secret2", hash_password("secret1"))


def test_password_check_is_case_sensitive():
    assert not verify_password("SECRET1", hash_password("secret1"))


def test_same_password_gives_a_different_hash_each_time():
    assert hash_password("secret1") != hash_password("secret1")


def test_stored_hash_names_the_method_and_hides_the_password():
    stored = hash_password("secret1")
    assert stored.startswith("pbkdf2_sha256$")
    assert "secret1" not in stored


def test_production_uses_600000_rounds():
    assert passwords.PRODUCTION_ITERATIONS == 600_000


@pytest.mark.parametrize(
    "bad", ["", "plain-text", "md5$1$abc$def", "pbkdf2_sha256$x$y$z"]
)
def test_a_damaged_or_foreign_hash_never_matches(bad):
    assert not verify_password("secret1", bad)


def test_weaker_hash_needs_rehash():
    assert needs_rehash(hash_password("secret1", iterations=10))


def test_current_hash_does_not_need_rehash():
    assert not needs_rehash(hash_password("secret1"))


@pytest.mark.parametrize("short", ["", "a", "12345"])
def test_password_under_6_characters_is_refused(short):
    with pytest.raises(InvalidInput, match="at least 6 characters"):
        validate_new_password(short)


def test_password_of_6_characters_is_accepted():
    validate_new_password("123456")
