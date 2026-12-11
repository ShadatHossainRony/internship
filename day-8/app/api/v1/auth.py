from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import AuthServiceDep, ClientIP
from app.db.models import User
from app.schemas.auth import Token
from app.schemas.user import UserRead, UserRegister

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, auth: AuthServiceDep) -> User:
    return auth.register(payload)


@router.post("/login")
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: AuthServiceDep, ip: ClientIP
) -> Token:
    """OAuth2 password form (form data, not JSON). The email goes in the `username` field."""
    return auth.login(form.username, form.password, ip)
