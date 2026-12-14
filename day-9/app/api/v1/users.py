import uuid

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, PaginationDep, UserServiceDep, get_current_user
from app.db.models import User
from app.schemas.user import RoleUpdate, UserRead, UserUpdate

# Every route here needs a valid token (deny by default). The routes only translate HTTP to a
# service call and back; who may do what is decided in UserService.
router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(get_current_user)])


@router.get("/me", response_model=UserRead)  # declared before /{user_id}
def read_me(current_user: CurrentUser) -> User:
    return current_user


@router.get("", response_model=list[UserRead])
def list_users(
    service: UserServiceDep, current_user: CurrentUser, page: PaginationDep
) -> list[User]:
    return service.list_users(current_user, page.skip, page.limit)


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: uuid.UUID, service: UserServiceDep, current_user: CurrentUser) -> User:
    return service.get_user(current_user, user_id)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: uuid.UUID, payload: UserUpdate, service: UserServiceDep, current_user: CurrentUser
) -> User:
    return service.update_user(current_user, user_id, payload)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: uuid.UUID, service: UserServiceDep, current_user: CurrentUser) -> None:
    service.delete_user(current_user, user_id)


@router.patch("/{user_id}/role", response_model=UserRead)
def change_role(
    user_id: uuid.UUID, payload: RoleUpdate, service: UserServiceDep, current_user: CurrentUser
) -> User:
    return service.change_role(current_user, user_id, payload.role)
