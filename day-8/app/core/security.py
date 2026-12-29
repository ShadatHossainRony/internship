"""Password hashing and JWT access tokens. Plain functions: no database, no FastAPI."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings
from app.core.exceptions import InvalidToken

# Argon2id with pwdlib's defaults: 64 MiB memory, 3 iterations, 4 lanes (RFC 9106's second
# recommended setting). The salt and settings are stored inside the hash string.
password_hash = PasswordHash.recommended()

# Checked when the email is unknown, so a login takes the same time whether or not the account
# exists (no user enumeration through timing).
DUMMY_HASH = password_hash.hash("dummy password for unknown emails")

# Fixed by the server. The token's own "alg" header is never trusted.
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> tuple[bool, str | None]:
    """(matches, new hash). The new hash is set when the stored one uses older settings."""
    return password_hash.verify_and_update(password, stored_hash)


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm=ALGORITHM)


def read_access_token(token: str, settings: Settings) -> uuid.UUID:
    """The user id in a valid, unexpired token. Raises InvalidToken otherwise."""
    try:
        # Checks the signature with our key and algorithm, and that exp, iat and sub exist and
        # exp hasn't passed.
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise InvalidToken(reason=type(error).__name__) from None
