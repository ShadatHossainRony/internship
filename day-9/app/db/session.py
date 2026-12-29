from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# One engine (and connection pool) for the whole process. pool_pre_ping replaces connections that
# the database closed while they sat in the pool, instead of failing the next request.
engine = create_engine(get_settings().database_url.get_secret_value(), pool_pre_ping=True)
SessionLocal = sessionmaker(engine)


def get_db() -> Iterator[Session]:
    """One session per request. It is closed after the request, even if the route fails; closing
    rolls back anything that wasn't committed."""
    with SessionLocal() as session:
        yield session


def check_database() -> None:
    """Runs at startup, so a wrong DATABASE_URL stops the app at once, not on the first request."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
