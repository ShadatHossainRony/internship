import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Project, ProjectMember

client = TestClient(app)


@pytest.fixture
def user():
    """Create a user through the API and delete it after the test."""
    email = f"test-{uuid.uuid4().hex[:8]}@example.com"
    payload = {"email": email, "username": "tester", "full_name": "Test User"}
    response = client.post("/users", json=payload)
    assert response.status_code == 201
    yield response.json()
    client.delete(f"/users/{response.json()['id']}")


def test_health():
    assert client.get("/health").json() == {"status": "ok", "app": "User API"}


def test_create_user(user):
    assert user["username"] == "tester"
    assert {"id", "created_at", "updated_at"} <= user.keys()


def test_email_is_stored_in_lowercase(user):
    payload = {"email": user["email"].upper(), "username": "other", "full_name": "Other"}
    response = client.post("/users", json=payload)
    assert response.status_code == 409


def test_duplicate_email_returns_409(user):
    payload = {"email": user["email"], "username": "other", "full_name": "Other"}
    response = client.post("/users", json=payload)
    assert response.status_code == 409
    assert response.json() == {"detail": "Email already registered"}


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"email": "not-an-email", "username": "abc", "full_name": "A"}, "email"),
        ({"email": "a@example.com", "username": "ab", "full_name": "A"}, "username"),
        ({"email": "a@example.com", "username": "abc"}, "full_name"),
    ],
)
def test_invalid_payload_returns_422(payload, field):
    response = client.post("/users", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


def test_get_user(user):
    response = client.get(f"/users/{user['id']}")
    assert response.status_code == 200
    assert response.json() == user


def test_get_missing_user_returns_404():
    assert client.get(f"/users/{uuid.uuid4()}").status_code == 404


def test_invalid_user_id_returns_422():
    assert client.get("/users/abc").status_code == 422


def test_list_users(user):
    response = client.get("/users", params={"limit": 100})
    assert user["id"] in [u["id"] for u in response.json()]
    assert client.get("/users", params={"limit": 1000}).status_code == 422


def test_update_user_changes_only_sent_fields(user):
    response = client.patch(f"/users/{user['id']}", json={"full_name": "New Name"})
    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    assert response.json()["username"] == "tester"


def test_delete_user(user):
    assert client.delete(f"/users/{user['id']}").status_code == 204
    assert client.get(f"/users/{user['id']}").status_code == 404


def test_update_to_taken_email_returns_409(user):
    other = client.post(
        "/users",
        json={
            "email": f"o-{uuid.uuid4().hex[:8]}@example.com",
            "username": "other",
            "full_name": "O",
        },
    ).json()
    response = client.patch(f"/users/{user['id']}", json={"email": other["email"]})
    assert response.status_code == 409
    assert client.get(f"/users/{user['id']}").json()["email"] == user["email"]
    client.delete(f"/users/{other['id']}")


def test_delete_project_owner_and_member(user):
    """An owner can't be deleted while they own a project (409); a member can (204)."""
    member = client.post(
        "/users",
        json={
            "email": f"m-{uuid.uuid4().hex[:8]}@example.com",
            "username": "member",
            "full_name": "M",
        },
    ).json()
    with SessionLocal() as db:
        project = Project(
            code=f"T-{uuid.uuid4().hex[:6]}", name="Test", owner_id=uuid.UUID(user["id"])
        )
        project.members.append(ProjectMember(user_id=uuid.UUID(member["id"])))
        db.add(project)
        db.commit()
        project_id = project.id

    assert client.delete(f"/users/{user['id']}").status_code == 409
    assert client.delete(f"/users/{member['id']}").status_code == 204

    with SessionLocal() as db:
        db.delete(db.get(Project, project_id))
        db.commit()
