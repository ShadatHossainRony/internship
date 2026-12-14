"""Role-based access: who may do what, checked through HTTP with real tokens."""

import uuid

import pytest

from tests.helpers import bearer, register_payload, token_with

USERS = "/api/v1/users"
SUCCESS = {"GET": 200, "PATCH": 200, "DELETE": 204}


@pytest.fixture
def as_user(member, admin, auth_headers):
    """(user, other user, user's headers) for the role "member" or "admin"."""

    def pick(role):
        user, other = (member, admin) if role == "member" else (admin, member)
        return user, other, auth_headers(user)

    return pick


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
@pytest.mark.parametrize(
    "role, target, expected",
    [
        ("member", "self", "ok"),
        ("member", "other", 403),
        ("member", "missing", 403),  # 403, not 404: a member can't probe which ids exist
        ("admin", "self", "ok"),
        ("admin", "other", "ok"),
        ("admin", "missing", 404),
    ],
)
def test_account_routes(client, as_user, method, role, target, expected):
    user, other, headers = as_user(role)
    user_id = {"self": user.id, "other": other.id, "missing": uuid.uuid4()}[target]
    body = {"full_name": "Changed"} if method == "PATCH" else None
    response = client.request(method, f"{USERS}/{user_id}", json=body, headers=headers)
    assert response.status_code == (SUCCESS[method] if expected == "ok" else expected)


@pytest.mark.parametrize(
    "role, target, expected",
    [
        ("member", "self", 403),
        ("member", "other", 403),
        ("admin", "self", 400),  # an admin can't demote themselves (last admin lock-out)
        ("admin", "other", 200),
        ("admin", "missing", 404),
    ],
)
def test_role_route(client, as_user, role, target, expected):
    user, other, headers = as_user(role)
    user_id = {"self": user.id, "other": other.id, "missing": uuid.uuid4()}[target]
    response = client.patch(f"{USERS}/{user_id}/role", json={"role": "admin"}, headers=headers)
    assert response.status_code == expected


@pytest.mark.parametrize("role, expected", [("member", 403), ("admin", 200)])
def test_only_admins_list_users(client, as_user, role, expected):
    _, _, headers = as_user(role)
    assert client.get(USERS, headers=headers).status_code == expected


def test_new_users_are_members_and_cant_pick_a_role(client):
    assert client.post("/api/v1/auth/register", json=register_payload()).json()["role"] == "member"
    response = client.post("/api/v1/auth/register", json=register_payload(role="admin"))
    assert response.status_code == 422


def test_role_change_applies_to_the_existing_token(client, member, admin, auth_headers):
    member_headers = auth_headers(member)
    assert client.get(USERS, headers=member_headers).status_code == 403
    client.patch(f"{USERS}/{member.id}/role", json={"role": "admin"}, headers=auth_headers(admin))
    assert client.get(USERS, headers=member_headers).status_code == 200


def test_role_claim_in_the_token_is_ignored(client, member):
    token = token_with({"sub": str(member.id), "role": "admin"})
    assert client.get(USERS, headers=bearer(token)).status_code == 403
