"""Plain helpers for tests. Fixtures are in conftest.py."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings

PASSWORD = "correct horse battery staple"


def database_url_for_tests() -> str:
    """DATABASE_URL with "_test" added to the database name, unless it already ends with it."""
    url = make_url(Settings().database_url.get_secret_value())
    if not url.database.endswith("_test"):
        url = url.set(database=f"{url.database}_test")
    return url.render_as_string(hide_password=False)


def register_payload(**fields) -> dict:
    return {
        "email": f"new-{uuid.uuid4().hex[:8]}@example.com",
        "username": "newbie",
        "full_name": "New User",
        "password": PASSWORD,
    } | fields


def token_with(claims: dict, key: str | None = None) -> str:
    """An HS256 token with chosen claims, to test how the API treats bad tokens."""
    now = datetime.now(UTC)
    key = key or get_settings().jwt_secret_key.get_secret_value()
    return jwt.encode({"iat": now, "exp": now + timedelta(minutes=5)} | claims, key, "HS256")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
