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


class TooLargeError(AppError):
    """The request carries more data than allowed."""


class UnsupportedTypeError(AppError):
    """The request carries a kind of content that isn't accepted."""


class UnavailableError(AppError):
    """A service the app depends on can't be reached right now."""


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


class FileNotFound(NotFoundError):
    message = "File not found"


class EmptyFile(RuleViolationError):
    message = "File is empty"


class FileTooLarge(TooLargeError):
    message = "File is larger than 5 MB"


class UnsupportedFileType(UnsupportedTypeError):
    message = "Only PNG, JPEG, PDF and plain text files are accepted"


class ObjectExists(ConflictError):
    message = "A stored file already has this name"


class StorageUnavailable(UnavailableError):
    message = "File storage is unavailable"
