"""Registration, login and JWT authentication through HTTP, on the test database."""

import uuid
from datetime import UTC, datetime

import jwt
import pytest

from app.core.config import get_settings
from app.db.models import User
from app.main import app
from app.schemas.user import UserRead
from tests.helpers import PASSWORD, bearer, register_payload, token_with

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/users/me"
PUBLIC_FIELDS = {"id", "email", "username", "full_name", "role", "created_at", "updated_at"}


def login(client, email, password=PASSWORD):
    return client.post(LOGIN, data={"username": email, "password": password})


def test_register_creates_a_member_and_returns_public_fields_only(client, db):
    response = client.post(REGISTER, json=register_payload(email="Alice@Example.com"))
    assert response.status_code == 201
    body = response.json()
    assert body.keys() == PUBLIC_FIELDS
    assert body["email"] == "alice@example.com" and body["role"] == "member"
    assert db.get(User, uuid.UUID(body["id"])).password_hash.startswith("$argon2id$")


def test_register_with_a_taken_email_returns_409(client, member):
    response = client.post(REGISTER, json=register_payload(email=member.email.upper()))
    assert response.status_code == 409
    assert response.json() == {"detail": "Email already registered"}


def test_login_returns_a_token_that_expires(client, member):
    response = login(client, member.email.upper())
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 30 * 60
    key = get_settings().jwt_secret_key.get_secret_value()
    claims = jwt.decode(body["access_token"], key, algorithms=["HS256"])
    assert claims["sub"] == str(member.id)
    assert claims["exp"] - claims["iat"] == 30 * 60


def test_token_lifetime_comes_from_the_settings(client, member):
    short = get_settings().model_copy(update={"access_token_expire_minutes": 5})
    app.dependency_overrides[get_settings] = lambda: short
    assert login(client, member.email).json()["expires_in"] == 5 * 60


def test_wrong_password_and_unknown_email_get_the_same_401(client, member):
    wrong_password = login(client, member.email, "not the right password")
    unknown_email = login(client, "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert (
        wrong_password.json() == unknown_email.json() == {"detail": "Incorrect email or password"}
    )
    assert wrong_password.headers["www-authenticate"] == "Bearer"


def test_soft_deleted_user_cant_log_in(client, make_user):
    user = make_user(deleted_at=datetime.now(UTC))
    assert login(client, user.email).status_code == 401


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/users"),
        ("GET", f"/api/v1/users/{uuid.uuid4()}"),
        ("PATCH", f"/api/v1/users/{uuid.uuid4()}"),
        ("DELETE", f"/api/v1/users/{uuid.uuid4()}"),
        ("PATCH", f"/api/v1/users/{uuid.uuid4()}/role"),
    ],
)
def test_every_users_route_needs_a_token(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_me_returns_the_logged_in_user(client, member, auth_headers):
    response = client.get(ME, headers=auth_headers(member))
    assert response.status_code == 200
    assert response.json() == UserRead.model_validate(member).model_dump(mode="json")


BAD_TOKENS = {
    "expired": lambda sub: token_with({"sub": sub, "exp": 0}),
    "other key": lambda sub: token_with({"sub": sub}, key="another-key-0123456789abcdefghijklmn"),
    "unsigned": lambda sub: jwt.encode({"sub": sub, "iat": 0, "exp": 9999999999}, None, "none"),
    "not a jwt": lambda sub: "abc.def",
    "unknown user": lambda sub: token_with({"sub": str(uuid.uuid4())}),
}


@pytest.mark.parametrize("make_token", BAD_TOKENS.values(), ids=BAD_TOKENS.keys())
def test_bad_tokens_get_401(client, member, make_token):
    response = client.get(ME, headers=bearer(make_token(str(member.id))))
    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_stops_working_when_the_user_is_soft_deleted(client, db, member, auth_headers):
    headers = auth_headers(member)
    member.deleted_at = datetime.now(UTC)
    db.commit()
    assert client.get(ME, headers=headers).status_code == 401
