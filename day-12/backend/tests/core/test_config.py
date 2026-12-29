"""Settings: secrets from the environment, refused when weak or missing."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

KEY = "k" * 32
DB = "postgresql+psycopg://user:db-password@localhost/db"


def test_secrets_have_no_default(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert {e["loc"][0] for e in error.value.errors()} == {"database_url", "jwt_secret_key"}


def test_values_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    monkeypatch.setenv("CORS_ORIGINS", '["https://app.example.com"]')
    settings = Settings(_env_file=None, database_url=DB, jwt_secret_key=KEY)
    assert settings.access_token_expire_minutes == 15
    assert settings.cors_origins == ["https://app.example.com"]


@pytest.mark.parametrize(
    "field, value",
    [
        ("jwt_secret_key", "short-key"),
        ("cors_origins", ["*"]),
        ("access_token_expire_minutes", 0),
        ("access_token_expire_minutes", 61),
    ],
)
def test_unsafe_values_are_refused(field, value):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **{"database_url": DB, "jwt_secret_key": KEY, field: value})
    assert error.value.errors()[0]["loc"] == (field,)


def test_secrets_are_hidden_when_printed():
    settings = Settings(_env_file=None, database_url=DB, jwt_secret_key=KEY)
    assert "db-password" not in repr(settings) and KEY not in repr(settings)
    assert settings.jwt_secret_key.get_secret_value() == KEY
