import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FileRead(BaseModel):
    """What a client sees of a file. No bucket or object name: clients only get signed URLs."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    created_at: datetime


class FileUrl(BaseModel):
    url: str
    expires_at: datetime
