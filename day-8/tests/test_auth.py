import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.db.models import User
from app.db.session import SessionLocal
from tests.conftest import PASSWORD


def signing_key() -> str:
    return get_settings().jwt_secret_key.get_secret_value()


def stored_hash(user_id: str) -> str:
    with SessionLocal() as db:
        return db.get(User, uuid.UUID(user_id)).password_hash


# Task 1: registration with password hashing


def test_register_returns_the_user_without_password_fields(make_user):
    user = make_user()
    assert user.keys() == {
        "id",
        "email",
        "username",
        "full_name",
        "role",
        "created_at",
        "updated_at",
    }


def test_password_is_stored_as_a_salted_argon2id_hash(make_user):
    first, second = make_user(), make_user()
    assert stored_hash(first["id"]).startswith("$argon2id$")
    assert PASSWORD not in stored_hash(first["id"])
    # Same password, different salt: different hashes.
    assert stored_hash(first["id"]) != stored_hash(second["id"])


def test_short_password_returns_422(client):
    payload = {"email": "s@example.com", "username": "abc", "full_name": "A", "password": "short"}
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_register_taken_email_returns_409(client, make_user):
    user = make_user()
    payload = {
        "email": user["email"].upper(),
        "username": "other",
        "full_name": "X",
        "password": PASSWORD,
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409


# Task 2: login with a JWT access token that expires


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


def test_login_returns_a_signed_token_that_expires(client, make_user):
    user = make_user()
    response = login(client, user["email"])
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 30 * 60

    claims = jwt.decode(body["access_token"], signing_key(), algorithms=["HS256"])
    assert claims["sub"] == user["id"]
    assert claims["exp"] - claims["iat"] == 30 * 60


def test_login_accepts_the_email_in_any_case(client, make_user):
    user = make_user()
    assert login(client, user["email"].upper()).status_code == 200


def test_wrong_password_and_unknown_email_get_the_same_answer(client, make_user):
    user = make_user()
    wrong_password = login(client, user["email"], "not the right password")
    unknown_email = login(client, "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert (
        wrong_password.json() == unknown_email.json() == {"detail": "Incorrect email or password"}
    )
    assert wrong_password.headers["www-authenticate"] == "Bearer"


# Task 3: the current_user dependency protects routes


def token_with(claims: dict, key: str | None = None, algorithm: str = "HS256") -> str:
    now = datetime.now(UTC)
    claims = {"iat": now, "exp": now + timedelta(minutes=5)} | claims
    return jwt.encode(claims, key or signing_key(), algorithm=algorithm)


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_protected_routes_need_a_token(client):
    for path in ("/api/v1/users/me", "/api/v1/users", f"/api/v1/users/{uuid.uuid4()}"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_me_returns_the_logged_in_user(client, make_user, auth):
    user = make_user()
    response = client.get("/api/v1/users/me", headers=auth(user))
    assert response.status_code == 200
    assert response.json() == user


def test_invalid_tokens_are_rejected(client, make_user):
    user = make_user()
    sub = user["id"]
    valid = token_with({"sub": sub})
    header, payload, signature = valid.split(".")
    other_payload = token_with({"sub": str(uuid.uuid4())}).split(".")[1]
    bad_tokens = {
        "expired": token_with({"sub": sub, "exp": datetime.now(UTC) - timedelta(seconds=1)}),
        "other key": token_with({"sub": sub}, key="another-key-0123456789abcdefghijklmnop"),
        "unsigned (alg none)": jwt.encode({"sub": sub, "exp": 9999999999, "iat": 0}, None, "none"),
        "payload changed": f"{header}.{other_payload}.{signature}",
        "no exp": jwt.encode({"sub": sub, "iat": 0}, signing_key(), "HS256"),
        "sub not a uuid": token_with({"sub": "admin"}),
        "not a jwt": "abc.def",
    }
    for name, token in bad_tokens.items():
        response = client.get("/api/v1/users/me", headers=bearer(token))
        assert response.status_code == 401, name
        assert response.json() == {"detail": "Could not validate credentials"}, name
    assert client.get("/api/v1/users/me", headers=bearer(valid)).status_code == 200


def test_token_of_a_deleted_user_is_rejected(client, make_user, auth):
    user = make_user()
    headers = auth(user)
    with SessionLocal() as db:
        db.delete(db.get(User, uuid.UUID(user["id"])))
        db.commit()
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
