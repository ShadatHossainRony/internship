"""The /users routes end to end, on the test database."""

from datetime import timedelta

from app.db.models import Project, ProjectMember, User
from app.schemas.user import UserRead

USERS = "/api/v1/users"


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "app": "User API"}


def test_admin_lists_users_a_page_at_a_time(client, admin, make_user, auth_headers):
    later = [make_user(created_at=admin.created_at + timedelta(minutes=m)) for m in (1, 2, 3)]
    ids = [str(user.id) for user in [admin, *later]]

    def page(**params):
        response = client.get(USERS, params=params, headers=auth_headers(admin))
        assert response.status_code == 200
        return [user["id"] for user in response.json()]

    assert page() == ids
    assert page(skip=1, limit=2) == ids[1:3]


def test_get_user(client, member, auth_headers):
    response = client.get(f"{USERS}/{member.id}", headers=auth_headers(member))
    assert response.status_code == 200
    assert response.json() == UserRead.model_validate(member).model_dump(mode="json")


def test_update_changes_only_the_sent_fields(client, member, auth_headers):
    response = client.patch(
        f"{USERS}/{member.id}", json={"full_name": "New Name"}, headers=auth_headers(member)
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    assert response.json()["username"] == "tester"


def test_update_to_a_taken_email_returns_409(client, member, admin, auth_headers):
    response = client.patch(
        f"{USERS}/{member.id}", json={"email": admin.email}, headers=auth_headers(member)
    )
    assert response.status_code == 409
    assert response.json() == {"detail": "Email already registered"}


def test_deleted_user_is_gone_and_their_token_stops_working(client, db, member, auth_headers):
    headers, user_id = auth_headers(member), member.id
    assert client.delete(f"{USERS}/{user_id}", headers=headers).status_code == 204
    assert db.get(User, user_id) is None
    assert client.get(f"{USERS}/me", headers=headers).status_code == 401


def test_project_owner_cant_be_deleted_but_a_project_member_can(
    client, db, make_user, auth_headers
):
    owner, teammate = make_user(), make_user()
    project = Project(code="P-1", name="Project", owner_id=owner.id)
    project.members.append(ProjectMember(user_id=teammate.id))
    db.add(project)
    db.commit()

    response = client.delete(f"{USERS}/{owner.id}", headers=auth_headers(owner))
    assert response.status_code == 409
    assert response.json() == {"detail": "User still owns projects"}
    response = client.delete(f"{USERS}/{teammate.id}", headers=auth_headers(teammate))
    assert response.status_code == 204
