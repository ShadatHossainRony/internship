"""Errors the services raise on purpose.

They say what went wrong in the app's own terms and know nothing about HTTP. app/api/errors.py
turns each kind of error into a status code, so the same service can be used by a CLI or a
background job, where status codes mean nothing.
"""


class AppError(Exception):
    message = "Something went wrong"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)


# Kinds of error. The API maps each kind, not each class, to one status code.


class AuthenticationError(AppError):
    """The caller couldn't be identified."""


class PermissionDeniedError(AppError):
    """The caller is known but not allowed to do this."""

    message = "Not enough permissions"


class NotFoundError(AppError):
    """The thing asked for doesn't exist."""


class ConflictError(AppError):
    """The change clashes with data that already exists."""

    message = "Conflicts with existing data"


class RuleViolationError(AppError):
    """The request is well formed but breaks a business rule."""


# The specific errors the services raise.


class InvalidCredentials(AuthenticationError):
    message = "Incorrect email or password"


class InvalidToken(AuthenticationError):
    message = "Could not validate credentials"

    def __init__(self, reason: str = "unknown_user") -> None:
        self.reason = reason  # for the audit log only, never sent to the client
        super().__init__()


class UserNotFound(NotFoundError):
    message = "User not found"


class EmailAlreadyRegistered(ConflictError):
    message = "Email already registered"


class UserOwnsProjects(ConflictError):
    message = "User still owns projects"


class CannotChangeOwnRole(RuleViolationError):
    message = "You can't change your own role"
