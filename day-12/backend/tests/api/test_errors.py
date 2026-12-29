"""Custom exceptions become HTTP responses in one place (app/api/errors.py).

The user service is a mock that raises each error, so no database or token is needed.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.api.errors import STATUS_CODES
from app.core.exceptions import (
    AppError,
    CannotChangeOwnRole,
    EmailAlreadyRegistered,
    InvalidCredentials,
    InvalidToken,
    PermissionDeniedError,
    UserNotFound,
    UserOwnsProjects,
)

USERS = "/api/v1/users"


def subclasses(cls: type) -> list[type]:
    return [c for sub in cls.__subclasses__() for c in (sub, *subclasses(sub))]


@pytest.mark.parametrize(
    "error, status_code",
    [
        (InvalidCredentials(), 401),
        (InvalidToken(), 401),
        (PermissionDeniedError(), 403),
        (UserNotFound(), 404),
        (EmailAlreadyRegistered(), 409),
        (UserOwnsProjects(), 409),
        (CannotChangeOwnRole(), 400),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, Exception) else str(value),
)
def test_service_errors_become_status_codes(offline_client, mock_user_service, error, status_code):
    mock_user_service.list_users.side_effect = error
    response = offline_client.get(USERS)
    assert response.status_code == status_code
    assert response.json() == {"detail": error.message}
    assert ("www-authenticate" in response.headers) == (status_code == 401)


def test_every_error_class_has_a_status_code():
    """A new error that isn't one of the kinds would quietly become a 400."""
    for error in subclasses(AppError):
        assert issubclass(error, tuple(STATUS_CODES)), error.__name__


def test_database_conflicts_get_a_generic_409(offline_client, mock_user_service, caplog):
    mock_user_service.list_users.side_effect = IntegrityError(
        "INSERT INTO users ...", {}, Exception('violates unique constraint "uq_users_email"')
    )
    response = offline_client.get(USERS)
    assert response.status_code == 409
    assert response.json() == {"detail": "Conflicts with existing data"}
    assert "uq_users_email" not in response.text
    assert "integrity_error" in caplog.text


def test_unexpected_errors_get_a_plain_500(offline_client, mock_user_service):
    mock_user_service.list_users.side_effect = RuntimeError("connect to db-password@10.0.0.5")
    response = offline_client.get(USERS)
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "db-password" not in response.text
