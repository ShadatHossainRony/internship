"""Builds the app: lifespan, middleware, error handlers and routers. No business logic here."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import SettingsDep
from app.api.errors import register_exception_handlers
from app.api.middleware import add_response_headers
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.session import check_database, engine

# Application and audit logs. They hold ids and IPs, never passwords, tokens or hashes.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup, before the first request: fail now if the database can't be reached.
    check_database()
    logger.info("startup app=%s", app.title)
    yield
    # Shutdown, after the last request: close the pooled database connections.
    engine.dispose()
    logger.info("shutdown app=%s", app.title)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    # Lets the listed browser frontends call the API, and nothing more. CORS only guards
    # browsers; the services still check the token and role themselves.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,  # exact origins from config, never "*"
        allow_credentials=False,  # the token is sent in the Authorization header, not a cookie
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    # Added last, so it is the outermost middleware: CORS preflight answers get the headers too.
    app.middleware("http")(add_response_headers)

    register_exception_handlers(app)
    app.include_router(api_router)

    # Not versioned: load balancers and uptime checks call it, and it never changes shape.
    @app.get("/health", tags=["health"])
    def health(settings: SettingsDep) -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()
