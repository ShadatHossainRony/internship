"""Fixtures shared by all tests.

Tests that touch the database use <name>_test (e.g. task_tracker_auth_test), never the development
database, and every one of them runs inside a transaction that is rolled back.
"""

import os

os.environ.setdefault("JWT_SECRET_KEY", "test-only-key-0123456789abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("CORS_ORIGINS", '["http://localhost:5173"]')

from tests.helpers import database_url_for_tests

# Before the app is imported: app.db.session creates its engine from DATABASE_URL at import.
os.environ["DATABASE_URL"] = database_url_for_tests()

import uuid
from pathlib import Path
from unittest.mock import create_autospec

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.api.deps import get_auth_service, get_current_user, get_user_service
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.db.session import engine, get_db
from app.main import app
from app.services.auth import AuthService
from app.services.user import UserService
from tests.helpers import PASSWORD, bearer

MIGRATIONS = Path(__file__).parents[1] / "migrations"


def pytest_collection_modifyitems(items):
    """Marks every test that needs PostgreSQL, so `pytest -m "not db"` runs the rest without it."""
    for item in items:
        if "database" in item.fixturenames:
            item.add_marker(pytest.mark.db)


# Database


@pytest.fixture(scope="session")
def database() -> None:
    """Creates the test database if it is missing and migrates it to head, once per run."""
    name = engine.url.database
    assert name.endswith("_test"), f"refusing to run tests against {name}"
    server = create_engine(engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        found = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        )
        if not found:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    server.dispose()

    config = Config()  # no alembic.ini: its logging setup would switch off the app's loggers
    config.set_main_option("script_location", str(MIGRATIONS))
    command.upgrade(config, "head")


@pytest.fixture
def db(database) -> Session:
    """A session inside a transaction that is rolled back after the test.

    With join_transaction_mode="create_savepoint", a commit in the code under test only releases
    a savepoint: the code behaves as in production, but nothing outlives the test.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(connection, join_transaction_mode="create_savepoint")
        yield session
        session.close()
        transaction.rollback()


# Clients


@pytest.fixture
def client(db) -> TestClient:
    """The whole app on the test session. "with" runs the lifespan (startup and shutdown)."""

    def get_test_db():
        db.expire_all()  # like a new session: nothing cached from the test or earlier requests
        try:
            yield db
        finally:
            db.rollback()  # like closing the session: drop anything not committed

    app.dependency_overrides[get_db] = get_test_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def mock_user_service() -> UserService:
    return create_autospec(UserService, instance=True)


@pytest.fixture
def mock_auth_service() -> AuthService:
    return create_autospec(AuthService, instance=True)


@pytest.fixture
def offline_client(mock_user_service, mock_auth_service) -> TestClient:
    """The HTTP layer alone: both services are mocks and the caller is an admin. No database."""
    app.dependency_overrides[get_user_service] = lambda: mock_user_service
    app.dependency_overrides[get_auth_service] = lambda: mock_auth_service
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4(), role="admin")
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


# Users and tokens


@pytest.fixture(scope="session")
def password_hash() -> str:
    """Argon2 is slow on purpose, so the test password is hashed once per run, not per user."""
    return hash_password(PASSWORD)


@pytest.fixture
def make_user(db, password_hash):
    """Saves a user with the test password and returns it. Fields can be overridden."""

    def make(**fields) -> User:
        defaults = {
            "email": f"user-{uuid.uuid4().hex[:8]}@example.com",
            "username": "tester",
            "full_name": "Test User",
            "password_hash": password_hash,
        }
        user = User(**(defaults | fields))
        db.add(user)
        db.commit()
        return user

    return make


@pytest.fixture
def member(make_user) -> User:
    return make_user()


@pytest.fixture
def admin(make_user) -> User:
    return make_user(role="admin")


@pytest.fixture
def auth_headers():
    """Authorization header with a real signed token for a user, without a login request."""

    def headers(user: User) -> dict[str, str]:
        return bearer(create_access_token(user.id, get_settings()))

    return headers
