"""Encryption of Sports Tracker secrets and hashing of the admin password."""

import pytest
from cryptography.fernet import Fernet

from move.security.encryption import (
    EncryptionKeyError,
    SecretUnreadableError,
    build_fernet,
    decrypt_secret,
    encrypt_secret,
)
from move.security.passwords import hash_password, verify_password


def test_secret_survives_encryption_and_is_not_stored_as_plain_text() -> None:
    fernet = Fernet(Fernet.generate_key())
    token = encrypt_secret("example-session-key", fernet)
    assert b"example-session-key" not in token
    assert decrypt_secret(token, fernet) == "example-session-key"


def test_secret_from_another_key_is_reported_as_unreadable() -> None:
    token = encrypt_secret("example", Fernet(Fernet.generate_key()))
    with pytest.raises(SecretUnreadableError):
        decrypt_secret(token, Fernet(Fernet.generate_key()))


def test_missing_or_invalid_key_gives_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("move.security.encryption.configured_key", lambda: None)
    with pytest.raises(EncryptionKeyError, match="not set"):
        build_fernet()
    with pytest.raises(EncryptionKeyError, match="not a valid"):
        build_fernet("too-short")


def test_password_hash_verifies_only_the_right_password() -> None:
    stored_hash = hash_password("correct horse")
    assert stored_hash.startswith("scrypt:")
    assert "$" not in stored_hash
    assert verify_password("correct horse", stored_hash)
    assert not verify_password("wrong horse", stored_hash)


def test_malformed_hash_never_matches() -> None:
    assert not verify_password("anything", "")
    assert not verify_password("anything", "scrypt:1:2:3:zz:zz")
    assert not verify_password("anything", "bcrypt:a:b:c:d:e")
