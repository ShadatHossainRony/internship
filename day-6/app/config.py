from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Values come from environment variables or a .env file, else the defaults below."""

    model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "User API"
    database_url: str = (
        "postgresql+psycopg://postgres_admin:admin_password@localhost:5432/task_tracker_alembic"
    )
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache  # read the environment once, not on every request
def get_settings() -> Settings:
    return Settings()
