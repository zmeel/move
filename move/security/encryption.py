"""Encrypt and decrypt Sports Tracker secrets (session keys, passwords) with Fernet.

The key comes from MOVE_ENCRYPTION_KEY. Decrypted values are never logged or shown.
"""

from cryptography.fernet import Fernet, InvalidToken

from move.config import get_settings


class EncryptionKeyError(RuntimeError):
    """MOVE_ENCRYPTION_KEY is missing or not a valid Fernet key."""


class SecretUnreadableError(RuntimeError):
    """A stored secret cannot be decrypted, usually because the encryption key changed."""


def configured_key() -> str | None:
    """Return MOVE_ENCRYPTION_KEY, or None when it is not set."""
    secret = get_settings().encryption_key
    return secret.get_secret_value() if secret else None


def build_fernet(key: str | None = None) -> Fernet:
    """Return a Fernet cipher for the given key, or for MOVE_ENCRYPTION_KEY."""
    key = key or configured_key()
    if not key:
        raise EncryptionKeyError("MOVE_ENCRYPTION_KEY is not set")
    try:
        return Fernet(key.encode())
    except ValueError as error:
        raise EncryptionKeyError("MOVE_ENCRYPTION_KEY is not a valid Fernet key") from error


def encrypt_secret(plaintext: str, fernet: Fernet | None = None) -> bytes:
    """Encrypt a secret for storage in the database."""
    return (fernet or build_fernet()).encrypt(plaintext.encode())


def decrypt_secret(token: bytes, fernet: Fernet | None = None) -> str:
    """Decrypt a secret from the database."""
    try:
        return (fernet or build_fernet()).decrypt(token).decode()
    except InvalidToken as error:
        raise SecretUnreadableError("Cannot decrypt: was MOVE_ENCRYPTION_KEY changed?") from error
