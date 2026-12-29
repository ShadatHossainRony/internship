import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import StoredFile


class FileRepository:
    """Every query on the files table. No rules and no commits, like UserRepository."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, file_id: uuid.UUID) -> StoredFile | None:
        return self.db.get(StoredFile, file_id)

    def list_for_owner(self, owner_id: uuid.UUID) -> list[StoredFile]:
        stmt = (
            select(StoredFile)
            .where(StoredFile.owner_id == owner_id)
            .order_by(StoredFile.created_at.desc(), StoredFile.id.desc())
        )
        return list(self.db.scalars(stmt))

    def add(self, file: StoredFile) -> None:
        self.db.add(file)
