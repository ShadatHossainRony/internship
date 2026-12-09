import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

# Stored in lowercase, so the unique email can't be registered again as "Alice@Example.com".
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class UserCreate(BaseModel):
    email: Email
    username: str = Field(min_length=3, max_length=30)
    full_name: str = Field(min_length=1, max_length=100)


class UserUpdate(BaseModel):
    """All fields are optional, so a PATCH can change only some of them."""

    email: Email | None = None
    username: str | None = Field(default=None, min_length=3, max_length=30)
    full_name: str | None = Field(default=None, min_length=1, max_length=100)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # allows building it from a SQLAlchemy object

    id: uuid.UUID
    email: EmailStr
    username: str
    full_name: str
    created_at: datetime
    updated_at: datetime
