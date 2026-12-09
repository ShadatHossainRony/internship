import time
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.config import Settings, get_settings
from app.routers import users

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(users.router)

# Allows a browser frontend running on another origin to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # A database constraint failed. The session is already rolled back by get_db.
    if "uq_users_email" in str(exc.orig):
        detail = "Email already registered"
    else:
        detail = "Conflicts with existing data"
    return JSONResponse(status_code=409, content={"detail": detail})


@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}
