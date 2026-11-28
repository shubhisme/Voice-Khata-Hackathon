"""Password hashing (argon2id) and session-token hashing (HMAC-SHA256).

Never log a password, a token, or a cookie value.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 8
# Caps hashing work per request; far above any real password.
MAX_PASSWORD_LENGTH = 256
SESSION_TOKEN_BYTES = 32

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters
# Verified against when the email is unknown, so both paths cost one argon2 verify.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_password_check(password: str) -> None:
    """Same cost as a real verify, for logins with an unknown email (timing parity)."""
    verify_password(_DUMMY_HASH, password)


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(SESSION_TOKEN_BYTES)


def hash_session_token(secret: str, token: str) -> str:
    """What the DB stores. Without APP_SECRET a leaked table cannot be replayed as cookies."""
    return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()
