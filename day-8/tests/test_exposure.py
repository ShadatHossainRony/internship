"""Task 6: no passwords, hashes, tokens or internals in responses or logs."""

import logging
import uuid

from app.db.models import Project
from app.db.session import SessionLocal
from app.repositories.user import UserRepository
from tests.conftest import PASSWORD


def has_key(data, name: str) -> bool:
    """True if `name` appears as a key anywhere in a JSON value."""
    if isinstance(data, dict):
        return any(name in key or has_key(value, name) for key, value in data.items())
    if isinstance(data, list):
        return any(has_key(item, name) for item in data)
    return False


def test_responses_never_contain_password_data(client, make_admin, auth):
    admin = make_admin()
    headers = auth(admin)
    responses = [
        client.get("/api/v1/users/me", headers=headers),
        client.get("/api/v1/users", headers=headers),
        client.patch(f"/api/v1/users/{admin['id']}", json={"full_name": "A"}, headers=headers),
    ]
    for response in responses:
        assert response.status_code == 200
        assert not has_key(response.json(), "password")
        assert "$argon2" not in response.text and PASSWORD not in response.text


def test_validation_errors_dont_echo_the_password(client):
    secret = "my-short-pass"
    payload = {"email": "v@example.com", "username": "abc", "full_name": "A", "password": secret}
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert secret not in response.text
    assert not has_key(response.json(), "input")
    assert response.json()["detail"][0]["loc"] == ["body", "password"]  # still says where


def test_database_errors_dont_reveal_the_schema(client, make_user, auth, monkeypatch):
    owner = make_user()
    with SessionLocal() as db:
        project = Project(
            code=f"E-{uuid.uuid4().hex[:6]}", name="E", owner_id=uuid.UUID(owner["id"])
        )
        db.add(project)
        db.commit()
        project_id = project.id
    url, headers = f"/api/v1/users/{owner['id']}", auth(owner)
    # Normally the service sees the projects first and says so.
    assert client.delete(url, headers=headers).json() == {"detail": "User still owns projects"}
    # If that check is skipped (as when two requests race), the foreign key refuses the delete and
    # the safety-net handler answers without table or constraint names.
    monkeypatch.setattr(UserRepository, "owns_projects", lambda self, user_id: False)
    response = client.delete(url, headers=headers)
    assert response.status_code == 409
    assert response.json() == {"detail": "Conflicts with existing data"}
    with SessionLocal() as db:
        db.delete(db.get(Project, project_id))
        db.commit()


def test_security_headers(client):
    response = client.get("/health")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "frame-ancestors 'none'"


def test_logs_record_events_without_secrets(client, make_user, caplog):
    caplog.set_level(logging.INFO, logger="app")
    user = make_user()
    ok = client.post("/api/v1/auth/login", data={"username": user["email"], "password": PASSWORD})
    token = ok.json()["access_token"]
    client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    # Mistakes real users make: the password in the email field, a wrong password, a bad token.
    client.post("/api/v1/auth/login", data={"username": PASSWORD, "password": "x"})
    client.post(
        "/api/v1/auth/login", data={"username": user["email"], "password": "wrong password"}
    )
    client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}x"})
    client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})  # member: denied

    logs = caplog.text
    for event in ("user_registered", "login_ok", "login_failed", "invalid_token", "access_denied"):
        assert event in logs
    assert user["id"] in logs  # who did it
    for secret in (PASSWORD, "wrong password", token, "$argon2", user["email"]):
        assert secret not in logs
