import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# OWASP's low-memory Argon2id setting, because the free host has 512 MB of RAM.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)

# Not a valid hash, so no password can ever match it. Used for eval users.
UNUSABLE_PASSWORD = "!"
# Checked when an email is unknown, so that login takes the same time either way.
DUMMY_HASH = _hasher.hash(secrets.token_urlsafe())


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return "tw_" + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """A fast hash is fine here: the token is 256 random bits, so it cannot be guessed."""
    return hashlib.sha256(token.encode()).hexdigest()
