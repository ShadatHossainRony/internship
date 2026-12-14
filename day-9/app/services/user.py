import logging
import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import (
    CannotChangeOwnRole,
    EmailAlreadyRegistered,
    PermissionDeniedError,
    UserNotFound,
    UserOwnsProjects,
)
from app.db.models import User
from app.repositories.user import UserRepository
from app.schemas.user import Role, UserUpdate

audit = logging.getLogger("app.audit")


class UserService:
    """The rules for reading and changing accounts. `actor` is the logged-in user making the
    request. The role always comes from the database row, never from the request or the token."""

    def __init__(self, db: Session, users: UserRepository) -> None:
        self.db = db
        self.users = users

    def list_users(self, actor: User, skip: int, limit: int) -> list[User]:
        self._require_admin(actor)
        return self.users.list(skip, limit)

    def get_user(self, actor: User, user_id: uuid.UUID) -> User:
        """Members may only use their own id; admins may use any id."""
        # Checked before the lookup, so a member can't find out which ids exist (403 either way).
        if user_id != actor.id and actor.role != "admin":
            audit.warning("access_denied user=%s reason=other_account", actor.id)
            raise PermissionDeniedError()
        user = self.users.get(user_id)
        if user is None:
            raise UserNotFound()
        return user

    def update_user(self, actor: User, user_id: uuid.UUID, changes: UserUpdate) -> User:
        user = self.get_user(actor, user_id)
        # Fields that were not sent (or sent as null) stay unchanged.
        data = changes.model_dump(exclude_none=True)
        if data.get("email", user.email) != user.email and self.users.get_by_email(data["email"]):
            raise EmailAlreadyRegistered()
        for field, value in data.items():
            setattr(user, field, value)
        self.db.commit()
        self.db.refresh(user)
        return user

    def delete_user(self, actor: User, user_id: uuid.UUID) -> None:
        user = self.get_user(actor, user_id)
        # Projects need an owner (the foreign key refuses the delete too); say why up front.
        if self.users.owns_projects(user.id):
            raise UserOwnsProjects()
        self.users.delete(user)
        self.db.commit()
        audit.info("user_deleted by=%s user=%s", actor.id, user_id)

    def change_role(self, actor: User, user_id: uuid.UUID, role: Role) -> User:
        self._require_admin(actor)
        # An admin can't demote themselves, so the last admin can't lock everyone out.
        if user_id == actor.id:
            raise CannotChangeOwnRole()
        user = self.get_user(actor, user_id)
        user.role = role
        self.db.commit()
        self.db.refresh(user)
        audit.info("role_changed by=%s user=%s role=%s", actor.id, user.id, role)
        return user

    @staticmethod
    def _require_admin(actor: User) -> None:
        if actor.role != "admin":
            audit.warning("access_denied user=%s reason=admin_only", actor.id)
            raise PermissionDeniedError()
