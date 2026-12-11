"""Unit tests for the service layer: no HTTP, no database.

The services get a fake repository and a mock session through their constructors, so each rule is
tested directly, and fast. The API tests in the other files check the same rules end to end.
"""

import uuid
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    CannotChangeOwnRole,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidToken,
    PermissionDeniedError,
    UserNotFound,
    UserOwnsProjects,
)
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.schemas.user import UserRegister, UserUpdate
from app.services.auth import AuthService
from app.services.user import UserService
from tests.conftest import PASSWORD

SETTINGS = Settings(_env_file=None, database_url="postgresql://unused", jwt_secret_key="k" * 32)


class FakeUserRepository:
    """Same methods as UserRepository, backed by a dict."""

    def __init__(self, *users: User, project_owners: set[uuid.UUID] = frozenset()) -> None:
        self.rows = {user.id: user for user in users}
        self.project_owners = project_owners

    def get(self, user_id):
        return self.rows.get(user_id)

    def get_by_email(self, email):
        return next((user for user in self.rows.values() if user.email == email), None)

    def list(self, skip, limit):
        return list(self.rows.values())[skip : skip + limit]

    def owns_projects(self, user_id):
        return user_id in self.project_owners

    def add(self, user):
        user.id = uuid.uuid4()  # the database would set it
        self.rows[user.id] = user

    def delete(self, user):
        del self.rows[user.id]


def user(role="member", **fields) -> User:
    defaults = {"email": f"{uuid.uuid4().hex[:8]}@example.com", "username": "u", "full_name": "U"}
    return User(id=uuid.uuid4(), role=role, **(defaults | fields))


def user_service(*users: User, **repo_options) -> tuple[UserService, Mock]:
    db = Mock(spec=Session)
    return UserService(db, FakeUserRepository(*users, **repo_options)), db


# UserService


def test_only_admins_list_users():
    member, admin = user(), user(role="admin")
    service, _ = user_service(member, admin)
    with pytest.raises(PermissionDeniedError):
        service.list_users(member, 0, 20)
    assert service.list_users(admin, 0, 20) == [member, admin]


def test_member_is_denied_before_the_lookup():
    member, admin = user(), user(role="admin")
    service, _ = user_service(member, admin)
    with pytest.raises(PermissionDeniedError):  # not UserNotFound: ids can't be probed
        service.get_user(member, uuid.uuid4())
    with pytest.raises(UserNotFound):
        service.get_user(admin, uuid.uuid4())
    assert service.get_user(member, member.id) is member


def test_update_commits_only_valid_changes():
    member, other = user(), user()
    service, db = user_service(member, other)
    with pytest.raises(EmailAlreadyRegistered):
        service.update_user(member, member.id, UserUpdate(email=other.email))
    db.commit.assert_not_called()

    service.update_user(member, member.id, UserUpdate(full_name="New"))
    assert member.full_name == "New" and member.email != other.email
    db.commit.assert_called_once()


def test_owner_of_projects_cant_be_deleted():
    owner = user()
    service, db = user_service(owner, project_owners={owner.id})
    with pytest.raises(UserOwnsProjects):
        service.delete_user(owner, owner.id)
    db.commit.assert_not_called()


def test_role_changes():
    member, admin = user(), user(role="admin")
    service, _ = user_service(member, admin)
    with pytest.raises(PermissionDeniedError):
        service.change_role(member, member.id, "admin")
    with pytest.raises(CannotChangeOwnRole):
        service.change_role(admin, admin.id, "member")
    assert service.change_role(admin, member.id, "admin").role == "admin"


# AuthService


def auth_service(*users: User) -> AuthService:
    return AuthService(Mock(spec=Session), FakeUserRepository(*users), SETTINGS)


def test_register_hashes_the_password_and_refuses_a_taken_email():
    existing = user(email="taken@example.com")
    service = auth_service(existing)
    data = {"username": "new", "full_name": "N", "password": PASSWORD}
    with pytest.raises(EmailAlreadyRegistered):
        service.register(UserRegister(email="Taken@Example.com", **data))
    created = service.register(UserRegister(email="new@example.com", **data))
    assert created.password_hash.startswith("$argon2id$")


def test_login():
    member = user(email="m@example.com", password_hash=hash_password(PASSWORD))
    service = auth_service(member)
    for email, password in [("m@example.com", "wrong password"), ("x@example.com", PASSWORD)]:
        with pytest.raises(InvalidCredentials):
            service.login(email, password, ip="test")
    token = service.login(" M@example.com ", PASSWORD, ip="test").access_token
    assert service.user_from_token(token, ip="test") is member


def test_token_must_be_valid_and_its_user_must_exist():
    service = auth_service()
    with pytest.raises(InvalidToken) as error:
        service.user_from_token("not-a-token", ip="test")
    assert error.value.reason == "DecodeError"
    with pytest.raises(InvalidToken):  # valid signature, but no such user
        service.user_from_token(create_access_token(uuid.uuid4(), SETTINGS), ip="test")
