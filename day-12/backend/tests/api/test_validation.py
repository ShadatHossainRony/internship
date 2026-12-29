"""422s from Pydantic, through the HTTP layer alone: the services are mocks, no database.

A rejected request must never reach a service.
"""

import uuid

import pytest

from tests.helpers import register_payload

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
USERS = "/api/v1/users"
USER = f"{USERS}/{uuid.uuid4()}"


def without(field: str) -> dict:
    return {k: v for k, v in register_payload().items() if k != field}


@pytest.mark.parametrize(
    "method, path, request_args, loc, error_type",
    [
        pytest.param("POST", REGISTER, {"json": without("password")}, "body.password", "missing",
                     id="register: no password"),
        pytest.param("POST", REGISTER, {"json": register_payload(password="short")},
                     "body.password", "string_too_short", id="register: short password"),
        pytest.param("POST", REGISTER, {"json": register_payload(password="x" * 129)},
                     "body.password", "string_too_long", id="register: long password"),
        pytest.param("POST", REGISTER, {"json": register_payload(password=123)},
                     "body.password", "string_type", id="register: password not a string"),
        pytest.param("POST", REGISTER, {"json": register_payload(email="not-an-email")},
                     "body.email", "value_error", id="register: bad email"),
        pytest.param("POST", REGISTER, {"json": register_payload(username="ab")},
                     "body.username", "string_too_short", id="register: short username"),
        pytest.param("POST", REGISTER, {"json": register_payload(role="admin")},
                     "body.role", "extra_forbidden", id="register: role field"),
        pytest.param("POST", LOGIN, {"data": {"username": "a@example.com"}},
                     "body.password", "missing", id="login: no password"),
        pytest.param("PATCH", USER, {"json": {"role": "admin"}},
                     "body.role", "extra_forbidden", id="update: role field"),
        pytest.param("PATCH", USER, {"json": {"full_name": ""}},
                     "body.full_name", "string_too_short", id="update: empty name"),
        pytest.param("PATCH", f"{USER}/role", {"json": {"role": "owner"}},
                     "body.role", "literal_error", id="role: unknown role"),
        pytest.param("GET", f"{USERS}/abc", {},
                     "path.user_id", "uuid_parsing", id="id not a uuid"),
        pytest.param("GET", USERS, {"params": {"limit": 0}},
                     "query.limit", "greater_than_equal", id="limit 0"),
        pytest.param("GET", USERS, {"params": {"limit": 101}},
                     "query.limit", "less_than_equal", id="limit 101"),
        pytest.param("GET", USERS, {"params": {"skip": -1}},
                     "query.skip", "greater_than_equal", id="skip -1"),
    ],
)  # fmt: skip
def test_invalid_requests_get_422_and_reach_no_service(
    offline_client,
    mock_user_service,
    mock_auth_service,
    method,
    path,
    request_args,
    loc,
    error_type,
):
    response = offline_client.request(method, path, **request_args)
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert (".".join(error["loc"]), error["type"]) == (loc, error_type)
    assert "input" not in error
    assert mock_user_service.method_calls == mock_auth_service.method_calls == []


def test_validation_errors_dont_echo_the_password(offline_client):
    response = offline_client.post(REGISTER, json=register_payload(password="my-short-pass"))
    assert response.status_code == 422
    assert "my-short-pass" not in response.text


def test_valid_query_reaches_the_service_parsed(offline_client, mock_user_service):
    mock_user_service.list_users.return_value = []
    assert offline_client.get(USERS).json() == []
    assert offline_client.get(USERS, params={"skip": "5", "limit": "10"}).json() == []
    pages = [c.args[1:] for c in mock_user_service.list_users.call_args_list]
    assert pages == [(0, 20), (5, 10)]
