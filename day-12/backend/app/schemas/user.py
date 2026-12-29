"""What the API accepts and returns for users. Separate from the table (app/db/models.py), so the
password hash and internal columns can never leak into a response by accident."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

# Stored in lowercase, so the unique email can't be registered again as "Alice@Example.com".
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Role = Literal["member", "admin"]


class UserRegister(BaseModel):
    # Unknown fields are refused, so a client can't send {"role": "admin"}.
    model_config = ConfigDict(extra="forbid")

    email: Email
    username: str = Field(min_length=3, max_length=30)
    full_name: str = Field(min_length=1, max_length=100)
    # NIST SP 800-63B-4: at least 15 characters when the password is the only factor, allow at
    # least 64, no composition rules (any characters, spaces included).
    password: str = Field(min_length=15, max_length=128)


class UserUpdate(BaseModel):
    """All fields are optional, so a PATCH can change only some of them. No role here."""

    model_config = ConfigDict(extra="forbid")

    email: Email | None = None
    username: str | None = Field(default=None, min_length=3, max_length=30)
    full_name: str | None = Field(default=None, min_length=1, max_length=100)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # allows building it from a SQLAlchemy object

    id: uuid.UUID
    email: EmailStr
    username: str
    full_name: str
    role: Role
    created_at: datetime
    updated_at: datetime


class RoleUpdate(BaseModel):
    """Body of the admin-only role change."""

    role: Role
