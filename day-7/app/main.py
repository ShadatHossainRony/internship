import logging
import time
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.config import Settings, get_settings
from app.routers import auth, users

# Application and audit logs. They hold ids and IPs, never passwords, tokens or hashes.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("app")

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(auth.router)
app.include_router(users.router)

# Lets the listed browser frontends call the API, and nothing more. CORS only guards browsers;
# the routes still check the token and role themselves.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # exact origins from config, never "*"
    allow_credentials=False,  # the token is sent in the Authorization header, not in a cookie
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_headers(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    # Responses carry personal data and tokens: browsers and proxies must not store them, guess
    # their type, or show them inside another site's frame.
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 copies the rejected value into "input", which would send a too-short
    # password back to the client (and into any proxy logs). Keep only where and why it failed.
    errors = [
        {key: value for key, value in error.items() if key != "input"} for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # A database constraint failed. The session is already rolled back by get_db. The constraint
    # name goes to the log only; the client gets a plain message without table or SQL details.
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    logger.warning("integrity_error constraint=%s path=%s", constraint, request.url.path)
    if "uq_users_email" in str(exc.orig):
        detail = "Email already registered"
    else:
        detail = "Conflicts with existing data"
    return JSONResponse(status_code=409, content={"detail": detail})


@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}
