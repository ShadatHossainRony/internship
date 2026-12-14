"""Service tests run without a database: a dict-backed repository and a mock session.

make_user, member and admin replace the root fixtures of the same name in this folder: here they
are plain objects in the fake repository, not rows.
"""

import uuid
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import User
from app.services.auth import AuthService
from app.services.user import UserService


class FakeUserRepository:
    """The same methods as UserRepository, over a dict."""

    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, User] = {}
        self.project_owners: set[uuid.UUID] = set()

    def get(self, user_id):
        return self.rows.get(user_id)

    def get_by_email(self, email):
        return next((user for user in self.rows.values() if user.email == email), None)

    def list(self, skip, limit):
        return list(self.rows.values())[skip : skip + limit]

    def owns_projects(self, user_id):
        return user_id in self.project_owners

    def add(self, user):
        user.id = uuid.uuid4()
        self.rows[user.id] = user

    def delete(self, user):
        del self.rows[user.id]


@pytest.fixture
def users() -> FakeUserRepository:
    return FakeUserRepository()


@pytest.fixture
def session() -> Mock:
    """Records commit/refresh calls. spec= makes a call to a method Session lacks fail."""
    return Mock(spec=Session)


@pytest.fixture
def user_service(session, users) -> UserService:
    return UserService(session, users)


@pytest.fixture
def auth_service(session, users) -> AuthService:
    settings = Settings(_env_file=None, database_url="postgresql://unused", jwt_secret_key="k" * 32)
    return AuthService(session, users, settings)


@pytest.fixture
def make_user(users, password_hash):
    def make(role="member", **fields) -> User:
        defaults = {
            "email": f"user-{uuid.uuid4().hex[:8]}@example.com",
            "username": "tester",
            "full_name": "Test User",
            "password_hash": password_hash,
        }
        user = User(role=role, **(defaults | fields))
        users.add(user)
        return user

    return make


@pytest.fixture
def member(make_user) -> User:
    return make_user()


@pytest.fixture
def admin(make_user) -> User:
    return make_user(role="admin")
