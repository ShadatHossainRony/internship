"""Headers added to every response, and CORS. Nothing here needs the database."""

import pytest

from app.core.exceptions import UserNotFound

ALLOWED_ORIGIN = "http://localhost:5173"


@pytest.mark.parametrize("fails", [False, True], ids=["success", "service error"])
def test_every_response_gets_the_security_headers(offline_client, mock_user_service, fails):
    mock_user_service.list_users.return_value = []
    if fails:
        mock_user_service.list_users.side_effect = UserNotFound()
    response = offline_client.get("/api/v1/users")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert float(response.headers["x-process-time-ms"]) >= 0


def preflight(client, origin=ALLOWED_ORIGIN, method="POST", headers="authorization,content-type"):
    return client.options(
        "/api/v1/users/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


def test_cors_allows_the_configured_origin(offline_client):
    response = preflight(offline_client)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_cors_refuses_other_origins(offline_client):
    response = preflight(offline_client, origin="https://evil.example")
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "request_args", [{"method": "PUT"}, {"headers": "x-role"}], ids=["method", "header"]
)
def test_cors_refuses_methods_and_headers_the_api_doesnt_use(offline_client, request_args):
    assert preflight(offline_client, **request_args).status_code == 400
