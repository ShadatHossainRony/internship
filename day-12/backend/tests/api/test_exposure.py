"""No passwords, hashes, tokens or schema details in responses or logs."""

import logging

from app.db.models import Project
from app.repositories.user import UserRepository
from tests.helpers import PASSWORD, bearer


def has_key(data, name: str) -> bool:
    if isinstance(data, dict):
        return any(name in key or has_key(value, name) for key, value in data.items())
    if isinstance(data, list):
        return any(has_key(item, name) for item in data)
    return False


def test_responses_never_contain_password_data(client, admin, auth_headers):
    headers = auth_headers(admin)
    responses = [
        client.get("/api/v1/users/me", headers=headers),
        client.get("/api/v1/users", headers=headers),
        client.patch(f"/api/v1/users/{admin.id}", json={"full_name": "A"}, headers=headers),
    ]
    for response in responses:
        assert response.status_code == 200
        assert not has_key(response.json(), "password")
        assert "$argon2" not in response.text


def test_database_errors_dont_reveal_the_schema(client, db, member, auth_headers, monkeypatch):
    """If the service's own check is skipped (two requests racing), the database refuses the
    delete and the safety-net handler answers without table or constraint names."""
    db.add(Project(code="P-1", name="Project", owner_id=member.id))
    db.commit()
    monkeypatch.setattr(UserRepository, "owns_projects", lambda self, user_id: False)
    response = client.delete(f"/api/v1/users/{member.id}", headers=auth_headers(member))
    assert response.status_code == 409
    assert response.json() == {"detail": "Conflicts with existing data"}


def test_logs_record_events_without_secrets(client, member, caplog):
    caplog.set_level(logging.INFO, logger="app")
    login = {"username": member.email, "password": PASSWORD}
    token = client.post("/api/v1/auth/login", data=login).json()["access_token"]
    client.post("/api/v1/auth/login", data={"username": PASSWORD, "password": "x"})
    client.post("/api/v1/auth/login", data=login | {"password": "wrong password"})
    client.get("/api/v1/users/me", headers=bearer(f"{token}x"))
    client.get("/api/v1/users", headers=bearer(token))

    for event in ("login_ok", "login_failed", "invalid_token", "access_denied"):
        assert event in caplog.text
    assert str(member.id) in caplog.text
    for secret in (PASSWORD, "wrong password", token, "$argon2", member.email):
        assert secret not in caplog.text
