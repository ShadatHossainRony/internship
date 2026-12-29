import uuid

from app.db.models import Project, ProjectMember
from app.db.session import SessionLocal


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "app": "User API"}


def test_list_users(client, make_admin, auth):
    admin = make_admin()
    response = client.get("/api/v1/users", params={"limit": 100}, headers=auth(admin))
    assert admin["id"] in [u["id"] for u in response.json()]
    assert (
        client.get("/api/v1/users", params={"limit": 1000}, headers=auth(admin)).status_code == 422
    )


def test_get_user(client, make_admin, auth):
    user = make_admin()
    headers = auth(user)
    assert client.get(f"/api/v1/users/{user['id']}", headers=headers).json() == user
    assert client.get(f"/api/v1/users/{uuid.uuid4()}", headers=headers).status_code == 404
    assert client.get("/api/v1/users/abc", headers=headers).status_code == 422


def test_update_user_changes_only_sent_fields(client, make_user, auth):
    user = make_user()
    response = client.patch(
        f"/api/v1/users/{user['id']}", json={"full_name": "New Name"}, headers=auth(user)
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    assert response.json()["username"] == "tester"


def test_update_to_taken_email_returns_409(client, make_user, auth):
    user, other = make_user(), make_user()
    response = client.patch(
        f"/api/v1/users/{user['id']}", json={"email": other["email"]}, headers=auth(user)
    )
    assert response.status_code == 409


def test_delete_user(client, make_user, auth):
    user = make_user()
    headers = auth(user)
    assert client.delete(f"/api/v1/users/{user['id']}", headers=headers).status_code == 204
    # The token is no longer accepted: its user is gone.
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401


def test_delete_project_owner_and_member(client, make_user, auth):
    """An owner can't be deleted while they own a project (409); a member can (204)."""
    owner, member = make_user(), make_user()
    with SessionLocal() as db:
        project = Project(
            code=f"T-{uuid.uuid4().hex[:6]}", name="Test", owner_id=uuid.UUID(owner["id"])
        )
        project.members.append(ProjectMember(user_id=uuid.UUID(member["id"])))
        db.add(project)
        db.commit()
        project_id = project.id

    assert client.delete(f"/api/v1/users/{owner['id']}", headers=auth(owner)).status_code == 409
    assert client.delete(f"/api/v1/users/{member['id']}", headers=auth(member)).status_code == 204

    with SessionLocal() as db:
        db.delete(db.get(Project, project_id))
        db.commit()
