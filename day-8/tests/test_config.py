"""Task 5: secrets from the environment, and CORS limited to the configured origins."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

KEY = "k" * 32
DB = "postgresql+psycopg://user:db-password@localhost/db"


def test_secrets_have_no_default(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)  # no environment, no .env
    missing = {e["loc"][0] for e in error.value.errors()}
    assert missing == {"database_url", "jwt_secret_key"}


def test_short_signing_key_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=DB, jwt_secret_key="secret")


def test_wildcard_cors_origin_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=DB, jwt_secret_key=KEY, cors_origins=["*"])


def test_secrets_are_hidden_when_printed():
    settings = Settings(_env_file=None, database_url=DB, jwt_secret_key=KEY)
    assert "db-password" not in repr(settings) and KEY not in repr(settings)
    assert settings.jwt_secret_key.get_secret_value() == KEY


def preflight(client, origin, method="POST", headers="authorization,content-type"):
    return client.options(
        "/api/v1/users/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


def test_cors_allows_only_the_configured_origin(client):
    allowed = preflight(client, "http://localhost:5173")
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in allowed.headers

    other = preflight(client, "https://evil.example")
    assert other.status_code == 400
    assert "access-control-allow-origin" not in other.headers


def test_cors_allows_only_the_methods_and_headers_used(client):
    assert preflight(client, "http://localhost:5173", method="PUT").status_code == 400
    assert preflight(client, "http://localhost:5173", headers="x-role").status_code == 400
