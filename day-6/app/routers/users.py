import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.database import SessionDep
from app.models import User
from app.schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


def get_user_or_404(user_id: uuid.UUID, db: SessionDep) -> User:
    """Dependency shared by the routes that take a user_id."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


UserDep = Annotated[User, Depends(get_user_or_404)]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: SessionDep) -> User:
    user = User(**payload.model_dump())
    db.add(user)
    db.commit()
    db.refresh(user)  # load id and created_at set by the database
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    db: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[User]:
    stmt = select(User).order_by(User.created_at).offset(skip).limit(limit)
    return list(db.scalars(stmt))


@router.get("/{user_id}", response_model=UserRead)
def get_user(user: UserDep) -> User:
    return user


@router.patch("/{user_id}", response_model=UserRead)
def update_user(payload: UserUpdate, user: UserDep, db: SessionDep) -> User:
    # Fields that were not sent (or sent as null) stay unchanged.
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user: UserDep, db: SessionDep) -> None:
    db.delete(user)
    db.commit()
