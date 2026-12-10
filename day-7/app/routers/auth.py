import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.config import SettingsDep
from app.database import SessionDep
from app.models import User
from app.schemas import Token, UserRead, UserRegister
from app.security import (
    DUMMY_HASH,
    client_ip,
    create_access_token,
    hash_password,
    password_hash,
)

router = APIRouter(prefix="/auth", tags=["auth"])
audit = logging.getLogger("app.audit")


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: SessionDep) -> User:
    # Only the hash is stored. UserRead has no password field, so it is never returned.
    user = User(
        **payload.model_dump(exclude={"password"}),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    audit.info("user_registered user=%s", user.id)
    return user


@router.post("/login")
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: SessionDep,
    settings: SettingsDep,
    response: Response,
) -> Token:
    """OAuth2 password form (form data, not JSON). The email goes in the `username` field."""
    # The same answer for an unknown email and a wrong password.
    invalid_login = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
        headers={"WWW-Authenticate": "Bearer"},
    )
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    # Failed logins log the IP only: the submitted email is personal data, and people sometimes
    # type their password into the email field.
    if user is None:
        password_hash.verify(form.password, DUMMY_HASH)  # same work as a real check
        audit.warning("login_failed ip=%s", client_ip(request))
        raise invalid_login
    valid, new_hash = password_hash.verify_and_update(form.password, user.password_hash)
    if not valid:
        audit.warning("login_failed ip=%s", client_ip(request))
        raise invalid_login
    if new_hash:  # the hash settings were raised since this password was stored
        user.password_hash = new_hash
        db.commit()

    audit.info("login_ok user=%s ip=%s", user.id, client_ip(request))
    response.headers["Cache-Control"] = "no-store"  # token responses must not be cached (RFC 6749)
    return Token(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_expire_minutes * 60,
    )
