"""The test database itself: its schema matches the models, and tests can't leak rows."""

import uuid

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.models import Base, User
from app.db.session import engine
from app.main import app
from tests.helpers import bearer


def test_migrations_match_the_models(db):
    """Fails when a model changes without a migration, like `alembic check`."""
    context = MigrationContext.configure(db.connection())
    assert compare_metadata(context, Base.metadata) == []


def test_committed_rows_stay_inside_the_test_transaction(db, member):
    assert db.get(User, member.id) is member
    with engine.connect() as other_connection:
        count = select(func.count()).select_from(User).where(User.id == member.id)
        assert other_connection.scalar(count) == 0


def test_the_real_session_dependency_works(database):
    """Every other API test replaces get_db. This read-only request goes through the real one."""
    token = create_access_token(uuid.uuid4(), get_settings())
    with TestClient(app) as client:
        response = client.get("/api/v1/users/me", headers=bearer(token))
    assert response.status_code == 401
