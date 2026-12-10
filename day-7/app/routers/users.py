import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.database import SessionDep
from app.models import User
from app.schemas import RoleUpdate, UserRead, UserUpdate
from app.security import CurrentUser, get_current_user, require_admin

# Every route here needs a valid token (deny by default). get_current_user runs once per
# request even when a route asks for it again, because dependencies are cached per request.
audit = logging.getLogger("app.audit")

# placeholder
router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(get_current_user)])


def get_allowed_user(user_id: uuid.UUID, db: SessionDep, current_user: CurrentUser) -> User:
    """The user in the path. Members may only use their own id; admins may use any id."""
    # Checked before the lookup, so a member can't find out which ids exist (403 either way).
    if user_id != current_user.id and current_user.role != "admin":
        audit.warning("access_denied user=%s reason=other_account", current_user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


UserDep = Annotated[User, Depends(get_allowed_user)]


@router.get("/me", response_model=UserRead)  # declared before /{user_id}
def read_me(current_user: CurrentUser) -> User:
    return current_user


@router.get("", response_model=list[UserRead], dependencies=[Depends(require_admin)])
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
def delete_user(user: UserDep, current_user: CurrentUser, db: SessionDep) -> None:
    user_id = user.id
    db.delete(user)
    db.commit()
    audit.info("user_deleted by=%s user=%s", current_user.id, user_id)


@router.patch("/{user_id}/role", response_model=UserRead, dependencies=[Depends(require_admin)])
def change_role(
    payload: RoleUpdate, user: UserDep, current_user: CurrentUser, db: SessionDep
) -> User:
    # An admin can't demote themselves, so the last admin can't lock everyone out.
    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You can't change your own role"
        )
    user.role = payload.role
    db.commit()
    db.refresh(user)
    audit.info("role_changed by=%s user=%s role=%s", current_user.id, user.id, user.role)
    return user
