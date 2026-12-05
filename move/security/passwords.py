"""Hash and check the admin password with scrypt from the Python standard library.

Create the value for MOVE_ADMIN_PASSWORD_HASH with:
    docker compose run --rm --no-deps app python -m move.security.passwords
"""

import getpass
import hashlib
import hmac
import os
import sys

HASH_SCHEME = "scrypt"
SCRYPT_COST = 2**15  # scrypt parameter N
SCRYPT_BLOCK_SIZE = 8  # scrypt parameter r
SCRYPT_PARALLELISM = 1  # scrypt parameter p
SCRYPT_MAX_MEMORY_BYTES = 64 * 1024 * 1024
SALT_BYTES = 16
KEY_BYTES = 32
HASH_PARTS = 6


def derive_key(password: str, salt: bytes, cost: int, block_size: int, parallelism: int) -> bytes:
    """Stretch a password into a key with scrypt."""
    return hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=cost,
        r=block_size,
        p=parallelism,
        maxmem=SCRYPT_MAX_MEMORY_BYTES,
        dklen=KEY_BYTES,
    )


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Return 'scrypt:N:r:p:<salt hex>:<key hex>'; no '$', so it is safe in a .env file."""
    salt = salt or os.urandom(SALT_BYTES)
    key = derive_key(password, salt, SCRYPT_COST, SCRYPT_BLOCK_SIZE, SCRYPT_PARALLELISM)
    parameters = f"{SCRYPT_COST}:{SCRYPT_BLOCK_SIZE}:{SCRYPT_PARALLELISM}"
    return f"{HASH_SCHEME}:{parameters}:{salt.hex()}:{key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Check a password against a stored hash; a malformed hash never matches."""
    parts = stored_hash.split(":")
    if len(parts) != HASH_PARTS or parts[0] != HASH_SCHEME:
        return False
    try:
        cost, block_size, parallelism = (int(part) for part in parts[1:4])
        salt, expected_key = bytes.fromhex(parts[4]), bytes.fromhex(parts[5])
        key = derive_key(password, salt, cost, block_size, parallelism)
    except ValueError:
        return False
    return hmac.compare_digest(key, expected_key)


def main() -> None:
    """Ask for a password twice and print its hash for MOVE_ADMIN_PASSWORD_HASH."""
    password = getpass.getpass("Nieuw wachtwoord voor Move: ")
    if password != getpass.getpass("Nog een keer: "):
        sys.exit("De wachtwoorden zijn niet gelijk.")
    if not password:
        sys.exit("Een leeg wachtwoord is niet toegestaan.")
    print(f"MOVE_ADMIN_PASSWORD_HASH={hash_password(password)}")


if __name__ == "__main__":
    main()
