"""Turns errors into HTTP responses, in one place. Routes and services never build error
responses themselves."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import (
    AppError,
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    RuleViolationError,
    TooLargeError,
    UnavailableError,
    UnsupportedTypeError,
)

logger = logging.getLogger("app")

# Each kind of service error and its status code. A new error class only needs a kind.
STATUS_CODES: dict[type[AppError], int] = {
    AuthenticationError: 401,
    PermissionDeniedError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    RuleViolationError: 400,
    TooLargeError: 413,
    UnsupportedTypeError: 415,
    UnavailableError: 503,
}


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    status_code = next((code for kind, code in STATUS_CODES.items() if isinstance(exc, kind)), 400)
    # A 401 says which scheme to use (RFC 6750).
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(status_code=status_code, content={"detail": exc.message}, headers=headers)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 copies the rejected value into "input", which would send a too-short
    # password back to the client (and into any proxy logs). Keep only where and why it failed.
    errors = [
        {key: value for key, value in error.items() if key != "input"} for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Safety net: the services check the known conflicts first, but two requests at the same
    # moment can both pass a check. The constraint name goes to the log; the client gets a plain
    # message without table or SQL details. The session is rolled back when get_db closes it.
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    logger.warning("integrity_error constraint=%s path=%s", constraint, request.url.path)
    return JSONResponse(status_code=409, content={"detail": ConflictError.message})


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # A bug. The traceback goes to the server log (the server re-raises it after this response);
    # the client gets the same JSON shape as every other error, with no details.
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
