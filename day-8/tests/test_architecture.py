"""The structure itself: layer boundaries, lifespan, versioning and central error handling."""

import ast
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.deps import get_current_user, get_user_service
from app.core.exceptions import (
    CannotChangeOwnRole,
    EmailAlreadyRegistered,
    InvalidToken,
    PermissionDeniedError,
    UserNotFound,
)
from app.db.models import User
from app.main import app

APP = Path(__file__).parent.parent / "app"

# What each layer may not import. Imports only point down: api -> services -> repositories -> db,
# and everything may use core and schemas. This is also what keeps imports free of cycles.
FORBIDDEN = {
    "core": {"fastapi", "app.api", "app.services", "app.repositories", "app.db", "app.schemas"},
    "db": {"fastapi", "app.api", "app.services", "app.repositories", "app.schemas"},
    "schemas": {"fastapi", "app.api", "app.services", "app.repositories", "app.db"},
    "repositories": {"fastapi", "app.api", "app.services"},
    "services": {"fastapi", "app.api"},
}


def imports_of(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layers_only_import_downwards(layer):
    for path in (APP / layer).glob("*.py"):
        for name in imports_of(path):
            bad = [f for f in FORBIDDEN[layer] if name == f or name.startswith(f + ".")]
            assert not bad, f"{path.relative_to(APP)} imports {name}"


def test_routes_are_versioned(client):
    assert client.post("/api/v1/auth/login", data={}).status_code == 422  # exists
    assert client.get("/users/me").status_code == 404  # the Day 7 path is gone
    assert client.get("/health").status_code == 200  # infrastructure route, not versioned


def test_lifespan_checks_the_database_and_closes_the_pool(monkeypatch):
    calls = []
    monkeypatch.setattr("app.main.check_database", lambda: calls.append("check"))
    monkeypatch.setattr("app.main.engine.dispose", lambda: calls.append("dispose"))
    with TestClient(app):
        assert calls == ["check"]  # before any request
    assert calls == ["check", "dispose"]


def test_app_refuses_to_start_without_a_database(monkeypatch):
    def unreachable():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr("app.main.check_database", unreachable)
    with pytest.raises(OperationalError), TestClient(app):
        pass


# Mocking at the API level: dependency_overrides swaps the service and the current user, so these
# tests need no database and no token.


class StubService:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def list_users(self, *args):
        raise self.error


def call_with(error: Exception):
    app.dependency_overrides[get_user_service] = lambda: StubService(error)
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4(), role="admin")
    try:
        # No "with": the lifespan (and its database check) doesn't run.
        return TestClient(app, raise_server_exceptions=False).get("/api/v1/users")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "error, status_code",
    [
        (InvalidToken(), 401),
        (PermissionDeniedError(), 403),
        (UserNotFound(), 404),
        (EmailAlreadyRegistered(), 409),
        (CannotChangeOwnRole(), 400),
    ],
)
def test_service_errors_map_to_status_codes(error, status_code):
    response = call_with(error)
    assert response.status_code == status_code
    assert response.json() == {"detail": error.message}
    assert ("www-authenticate" in response.headers) == (status_code == 401)


def test_unexpected_errors_return_a_plain_500():
    response = call_with(RuntimeError("connection to db-password@10.0.0.5 failed"))
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "db-password" not in response.text
