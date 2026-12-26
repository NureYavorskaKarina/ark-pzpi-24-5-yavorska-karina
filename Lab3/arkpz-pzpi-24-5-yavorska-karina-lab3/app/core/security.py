"""Password hashing and opaque access tokens."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime

# scrypt parameters recommended by OWASP for interactive logins.
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEY_BYTES = 64
SALT_BYTES = 16
TOKEN_BYTES = 32


def utc_now() -> datetime:
    """Current time in UTC; all timestamps in the database are stored in UTC."""
    return datetime.now(UTC)


def hash_password(password: str, salt: str | None = None) -> str:
    """Return ``salt$hash`` where hash is the scrypt key of the password."""
    salt = salt or secrets.token_hex(SALT_BYTES)
    key = hashlib.scrypt(
        password.encode(),
        salt=salt.encode(),
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_KEY_BYTES,
    )
    return f"{salt}${key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Compare a password with a stored hash in constant time."""
    salt = stored_hash.split("$", 1)[0]
    return hmac.compare_digest(hash_password(password, salt), stored_hash)


# Used when the user does not exist, so that response time does not reveal it.
DUMMY_PASSWORD_HASH = hash_password("no-such-user")


def new_token() -> str:
    """Generate a random URL-safe token (shown to the client only once)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_digest(token: str) -> str:
    """SHA-256 of a token; only digests are stored in the database."""
    return hashlib.sha256(token.encode()).hexdigest()
