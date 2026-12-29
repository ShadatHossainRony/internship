import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath

from sqlalchemy.orm import Session

from app.core.exceptions import EmptyFile, FileNotFound, FileTooLarge, UnsupportedFileType
from app.db.models import StoredFile, User
from app.repositories.file import FileRepository
from app.schemas.file import FileUrl
from app.storage.gcs import FileStorage

audit = logging.getLogger("app.audit")

MAX_BYTES = 5 * 1024 * 1024
URL_LIFETIME = timedelta(minutes=15)

# The first bytes of each accepted binary type. Anything else must be text: valid UTF-8 without
# control characters other than tabs and line breaks.
SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"%PDF-": "application/pdf",
}
CONTROL = re.compile(rb"[\x00-\x08\x0e-\x1f]")


def detect_type(data: bytes) -> str | None:
    """The content type from the bytes themselves; the client's Content-Type is ignored."""
    for signature, content_type in SIGNATURES.items():
        if data.startswith(signature):
            return content_type
    if CONTROL.search(data):
        return None
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return "text/plain"  # also HTML or SVG: stored and served as plain text, never rendered


def clean_filename(name: str) -> str:
    """The last part of the path, without control characters or quotes, at most 200 characters."""
    name = PurePosixPath(name.replace("\\", "/")).name
    name = "".join(char for char in name if char.isprintable() and char != '"').strip()
    return name[:200] or "file"


class FileService:
    """Uploads and downloads. A file belongs to whoever uploaded it; admins may download any."""

    def __init__(self, db: Session, files: FileRepository, storage: FileStorage) -> None:
        self.db = db
        self.files = files
        self.storage = storage

    def upload(self, actor: User, filename: str, data: bytes) -> StoredFile:
        if not data:
            raise EmptyFile()
        if len(data) > MAX_BYTES:
            raise FileTooLarge()
        content_type = detect_type(data)
        if content_type is None:
            raise UnsupportedFileType()

        # The id is made here, not by the database, so the bytes can be stored before the row.
        file = StoredFile(
            id=uuid.uuid4(),
            owner_id=actor.id,
            filename=clean_filename(filename),
            content_type=content_type,
            size=len(data),
        )
        # Storage can be slow. Ending the transaction that loaded the user hands its connection
        # back to the pool, so a slow upload doesn't hold one while it waits (§19).
        self.db.commit()
        self.storage.upload(file.object_name, data, content_type)
        # Only a stored file gets a row; if the upload failed, nothing was written.
        self.files.add(file)
        self.db.commit()
        self.db.refresh(file)
        audit.info("file_uploaded user=%s file=%s size=%s", file.owner_id, file.id, file.size)
        return file

    def list_files(self, actor: User) -> list[StoredFile]:
        return self.files.list_for_owner(actor.id)

    def download_url(self, actor: User, file_id: uuid.UUID) -> FileUrl:
        file = self.files.get(file_id)
        # Someone else's file is "not found" too, so ids can't be probed.
        if file is None or (file.owner_id != actor.id and actor.role != "admin"):
            raise FileNotFound()
        expires_at = datetime.now(UTC) + URL_LIFETIME
        url = self.storage.signed_url(file.object_name, file.filename, URL_LIFETIME)
        audit.info("file_url user=%s file=%s owner=%s", actor.id, file.id, file.owner_id)
        return FileUrl(url=url, expires_at=expires_at)
