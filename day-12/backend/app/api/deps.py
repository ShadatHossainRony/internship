"""Reusable dependencies: how a request gets its session, services and user.

This is the only place that builds services, so a test can swap any of them with
app.dependency_overrides. FastAPI caches each dependency once per request: the session, the
service and the current user below are each created once, however many routes and dependencies
ask for them.
"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import API_V1_PREFIX, Settings, get_settings
from app.db.models import User
from app.db.session import get_db
from app.repositories.file import FileRepository
from app.repositories.user import UserRepository
from app.services.auth import AuthService
from app.services.file import FileService
from app.services.user import UserService
from app.storage.gcs import FileStorage

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_db)]


def get_auth_service(db: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(db, UserRepository(db), settings)


def get_user_service(db: SessionDep) -> UserService:
    return UserService(db, UserRepository(db))


@lru_cache  # one client and one set of credentials for the whole process
def get_file_storage() -> FileStorage:
    settings = get_settings()
    return FileStorage(settings.gcs_bucket, settings.gcs_public_url)


def get_file_service(
    db: SessionDep, storage: Annotated[FileStorage, Depends(get_file_storage)]
) -> FileService:
    return FileService(db, FileRepository(db), storage)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
FileServiceDep = Annotated[FileService, Depends(get_file_service)]


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


ClientIP = Annotated[str, Depends(get_client_ip)]

# Reads "Authorization: Bearer <token>" (401 if missing); adds the Authorize button to /docs.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{API_V1_PREFIX}/auth/login")


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], auth: AuthServiceDep, ip: ClientIP
) -> User:
    """The logged-in user. The service raises InvalidToken (401) otherwise."""
    return auth.user_from_token(token, ip)


CurrentUser = Annotated[User, Depends(get_current_user)]


class Pagination:
    """?skip=&limit= with the same limits on every list route."""

    def __init__(
        self,
        skip: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> None:
        self.skip = skip
        self.limit = limit


PaginationDep = Annotated[Pagination, Depends()]
