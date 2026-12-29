"""The structure: layer boundaries, versioning and lifespan."""

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app

APP = Path(__file__).parents[1] / "app"

# Imports only point down: api -> services -> repositories -> db, and every layer may use core
# and schemas. Services also use storage, which, like core, depends on nothing of the app.
# This also keeps the imports free of cycles.
FORBIDDEN = {
    "core": {"fastapi", "app.api", "app.services", "app.repositories", "app.db", "app.schemas"},
    "storage": {"fastapi", "app.api", "app.services", "app.repositories", "app.db", "app.schemas"},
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


def test_routes_are_versioned(offline_client):
    assert offline_client.post("/api/v1/auth/login", data={}).status_code == 422
    assert offline_client.get("/users/me").status_code == 404
    assert offline_client.get("/health").status_code == 200


def test_lifespan_checks_the_database_and_closes_the_pool(monkeypatch):
    calls = []
    monkeypatch.setattr("app.main.check_database", lambda: calls.append("check"))
    monkeypatch.setattr("app.main.engine.dispose", lambda: calls.append("dispose"))
    with TestClient(app):
        assert calls == ["check"]
    assert calls == ["check", "dispose"]


def test_app_refuses_to_start_without_a_database(monkeypatch):
    def unreachable():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr("app.main.check_database", unreachable)
    with pytest.raises(OperationalError), TestClient(app):
        pass
