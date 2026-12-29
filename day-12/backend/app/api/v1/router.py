from fastapi import APIRouter

from app.api.v1 import auth, files, users
from app.core.config import API_V1_PREFIX

# Version 1 of the API. A v2 would be a new package with its own router, and both could be
# served side by side while clients move over.
api_router = APIRouter(prefix=API_V1_PREFIX)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(files.router)
