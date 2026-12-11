"""Task 4: role-based authorization, checked on the server."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.make_admin import make_admin as promote
from tests.conftest import PASSWORD


def test_new_users_are_members_and_cant_choose_a_role(client, make_user):
    assert make_user()["role"] == "member"
    payload = {
        "email": f"r-{uuid.uuid4().hex[:8]}@example.com",
        "username": "sneaky",
        "full_name": "S",
        "password": PASSWORD,
        "role": "admin",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "role"]


def test_member_cant_give_themselves_admin(client, make_user, auth):
    member = make_user()
    headers = auth(member)
    response = client.patch(
        f"/api/v1/users/{member['id']}", json={"role": "admin"}, headers=headers
    )
    assert response.status_code == 422
    response = client.patch(
        f"/api/v1/users/{member['id']}/role", json={"role": "admin"}, headers=headers
    )
    assert response.status_code == 403
    assert client.get("/api/v1/users/me", headers=headers).json()["role"] == "member"


def test_only_admins_list_users(client, make_user, make_admin, auth):
    assert client.get("/api/v1/users", headers=auth(make_user())).status_code == 403
    assert client.get("/api/v1/users", headers=auth(make_admin())).status_code == 200


def test_members_only_reach_their_own_account(client, make_user, auth):
    member, other = make_user(), make_user()
    headers = auth(member)
    assert client.get(f"/api/v1/users/{member['id']}", headers=headers).status_code == 200
    for path in (
        f"/api/v1/users/{other['id']}",
        f"/api/v1/users/{uuid.uuid4()}",
    ):  # 403 even if it doesn't exist
        assert client.get(path, headers=headers).status_code == 403
        assert client.patch(path, json={"full_name": "X"}, headers=headers).status_code == 403
        assert client.delete(path, headers=headers).status_code == 403


def test_admin_manages_other_accounts(client, make_user, make_admin, auth):
    admin, member = make_admin(), make_user()
    headers = auth(admin)
    response = client.patch(
        f"/api/v1/users/{member['id']}", json={"full_name": "Edited"}, headers=headers
    )
    assert response.status_code == 200
    assert client.get(f"/api/v1/users/{uuid.uuid4()}", headers=headers).status_code == 404
    assert client.delete(f"/api/v1/users/{member['id']}", headers=headers).status_code == 204


def test_admin_changes_roles_and_it_applies_at_once(client, make_user, make_admin, auth):
    admin, member = make_admin(), make_user()
    member_headers = auth(member)
    response = client.patch(
        f"/api/v1/users/{member['id']}/role", json={"role": "admin"}, headers=auth(admin)
    )
    assert response.status_code == 200 and response.json()["role"] == "admin"
    # The role is read from the database on each request: the member's current token works.
    assert client.get("/api/v1/users", headers=member_headers).status_code == 200
    bad_role = client.patch(
        f"/api/v1/users/{member['id']}/role", json={"role": "owner"}, headers=auth(admin)
    )
    assert bad_role.status_code == 422


def test_admin_cant_change_their_own_role(client, make_admin, auth):
    admin = make_admin()
    response = client.patch(
        f"/api/v1/users/{admin['id']}/role", json={"role": "member"}, headers=auth(admin)
    )
    assert response.status_code == 400


def test_a_role_claim_in_the_token_is_ignored(client, make_user):
    member = make_user()
    now = datetime.now(UTC)
    claims = {"sub": member["id"], "role": "admin", "iat": now, "exp": now + timedelta(minutes=5)}
    token = jwt.encode(claims, get_settings().jwt_secret_key.get_secret_value(), algorithm="HS256")
    response = client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_make_admin_script(client, make_user, auth):
    user = make_user()
    assert promote(user["email"].upper())
    assert client.get("/api/v1/users/me", headers=auth(user)).json()["role"] == "admin"
    assert not promote("nobody@example.com")
