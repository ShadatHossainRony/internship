import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres_admin:admin_password@localhost:5432/task_tracker",
)

# echo=True prints every SQL statement, so N+1 queries are easy to spot.
engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(engine)
