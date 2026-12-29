from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables, then the .env file. Secrets have no default, so the app
    refuses to start without them instead of running with a value from the code."""

    model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "User API"

    # Secrets. SecretStr prints as "**********" in repr, logs and tracebacks.
    database_url: SecretStr
    jwt_secret_key: SecretStr = Field(min_length=32)  # HS256 needs a long random key

    access_token_expire_minutes: int = Field(default=30, ge=1, le=60)  # short-lived tokens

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


SettingsDep = Annotated[Settings, Depends(get_settings)]
