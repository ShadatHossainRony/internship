import os
import uuid

# Tests sign their own tokens; a real key comes from .env or the environment.
os.environ.setdefault("JWT_SECRET_KEY", "test-only-key-0123456789abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("CORS_ORIGINS", '["http://localhost:5173"]')

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import User
from app.db.session import SessionLocal
from app.main import app
from app.schemas.user import UserRead

PASSWORD = "correct horse battery staple"


@pytest.fixture
def client():
    # "with" runs the lifespan: the startup database check, then the shutdown cleanup.
    with TestClient(app) as client:
        yield client


@pytest.fixture
def make_user(client):
    """Registers users through the API and deletes them after the test."""
    ids = []

    def make(**fields):
        payload = {
            "email": f"t-{uuid.uuid4().hex[:8]}@example.com",
            "username": "tester",
            "full_name": "Test User",
            "password": PASSWORD,
        } | fields
        response = client.post("/api/v1/auth/register", json=payload)
        assert response.status_code == 201, response.text
        ids.append(uuid.UUID(response.json()["id"]))
        return response.json()

    yield make
    with SessionLocal() as db:
        db.execute(delete(User).where(User.id.in_(ids)))
        db.commit()


@pytest.fixture
def auth(client):
    """Logs a user in and returns the Authorization header for their token."""

    def headers(user, password=PASSWORD):
        response = client.post(
            "/api/v1/auth/login", data={"username": user["email"], "password": password}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return headers


@pytest.fixture
def make_admin(make_user):
    """A registered user promoted to admin, the way app.make_admin does it."""

    def make():
        user = make_user()
        with SessionLocal() as db:
            row = db.get(User, uuid.UUID(user["id"]))
            row.role = "admin"
            db.commit()
            db.refresh(row)  # updated_at changed too
            return UserRead.model_validate(row).model_dump(mode="json")

    return make
