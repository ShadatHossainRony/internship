import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from app.config import Settings, SettingsDep
from app.database import SessionDep
from app.models import User

audit = logging.getLogger("app.audit")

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


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm=ALGORITHM)


# Reads "Authorization: Bearer <token>" (401 if missing); adds the Authorize button to /docs.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def get_current_user(
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    db: SessionDep,
    settings: SettingsDep,
) -> User:
    """The logged-in user, from a valid, unexpired access token. Raises 401 otherwise."""
    invalid_token = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # Checks the signature with our key and algorithm, and that exp, iat and sub exist and
        # exp hasn't passed.
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
        user = db.get(User, uuid.UUID(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError) as error:
        # The reason (expired, bad signature...) is logged; the client only gets a 401. The token
        # itself is never logged.
        audit.warning("invalid_token reason=%s ip=%s", type(error).__name__, client_ip(request))
        raise invalid_token from None
    # The token is only a claim: the user must still exist.
    if user is None or user.deleted_at is not None:
        raise invalid_token
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(current_user: CurrentUser) -> User:
    """RBAC: only admins pass. The role comes from the database row loaded for this request,
    never from the request body, a header or the token."""
    if current_user.role != "admin":
        audit.warning("access_denied user=%s reason=admin_only", current_user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    return current_user


AdminUser = Annotated[User, Depends(require_admin)]
