import uuid

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.db.models import Project, User


class UserRepository:
    """Every query on users, in one place. No rules and no commits: the service decides what is
    allowed and when the transaction ends."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email))

    def list(self, skip: int, limit: int) -> list[User]:
        stmt = select(User).order_by(User.created_at, User.id).offset(skip).limit(limit)
        return list(self.db.scalars(stmt))

    def owns_projects(self, user_id: uuid.UUID) -> bool:
        return bool(self.db.scalar(select(exists().where(Project.owner_id == user_id))))

    def add(self, user: User) -> None:
        self.db.add(user)

    def delete(self, user: User) -> None:
        self.db.delete(user)
