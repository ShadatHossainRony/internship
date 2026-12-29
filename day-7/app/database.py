from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

engine = create_engine(get_settings().database_url.get_secret_value())
SessionLocal = sessionmaker(engine)


def get_db() -> Iterator[Session]:
    """One session per request. It is closed after the request, even if the route fails."""
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
