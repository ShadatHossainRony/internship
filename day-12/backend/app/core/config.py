from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Every route of version 1 starts with this. A breaking change would go in /api/v2.
API_V1_PREFIX = "/api/v1"

# Docker Compose mounts each secret as a file here, e.g. /run/secrets/jwt_secret_key.
SECRETS_DIR = Path("/run/secrets")


class Settings(BaseSettings):
    """Read from environment variables, then the .env file, then secret files. Secrets have no
    default, so the app refuses to start without them instead of running with a value from the
    code."""

    model_config = SettingsConfigDict(
        env_file=".env", secrets_dir=SECRETS_DIR if SECRETS_DIR.is_dir() else None
    )

    app_name: str = "User API"

    # Secrets. SecretStr prints as "**********" in repr, logs and tracebacks.
    database_url: SecretStr
    jwt_secret_key: SecretStr = Field(min_length=32)  # HS256 needs a long random key

    access_token_expire_minutes: int = Field(default=30, ge=1, le=60)  # short-lived tokens

    # Uploaded files. The bucket is private; clients download through signed URLs, which point
    # to gcs_public_url when it's set (the local emulator) and to storage.googleapis.com otherwise.
    gcs_bucket: str = "user-files"
    gcs_public_url: str | None = None

    # Browser origins allowed to call the API. Empty: no cross-origin browser access.
    cors_origins: list[str] = []

    @field_validator("cors_origins")
    @classmethod
    def no_wildcard(cls, origins: list[str]) -> list[str]:
        if "*" in origins:
            raise ValueError('list the exact origins; "*" would allow every website')
        return origins


@lru_cache  # read the environment once, not on every request
def get_settings() -> Settings:
    return Settings()
