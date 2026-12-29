import uuid

from fastapi import APIRouter, Depends, UploadFile, status

from app.api.deps import CurrentUser, FileServiceDep, get_current_user
from app.db.models import StoredFile
from app.schemas.file import FileRead, FileUrl
from app.services.file import MAX_BYTES

# Every route needs a valid token. Each user sees their own files; FileService decides the rest.
router = APIRouter(prefix="/files", tags=["files"], dependencies=[Depends(get_current_user)])


@router.post("", response_model=FileRead, status_code=status.HTTP_201_CREATED)
def upload_file(file: UploadFile, service: FileServiceDep, current_user: CurrentUser) -> StoredFile:
    # One byte more than allowed is enough to know it's too large; the rest is never read.
    data = file.file.read(MAX_BYTES + 1)
    return service.upload(current_user, file.filename or "", data)


@router.get("", response_model=list[FileRead])
def list_files(service: FileServiceDep, current_user: CurrentUser) -> list[StoredFile]:
    return service.list_files(current_user)


@router.get("/{file_id}/url", response_model=FileUrl)
def download_url(file_id: uuid.UUID, service: FileServiceDep, current_user: CurrentUser) -> FileUrl:
    return service.download_url(current_user, file_id)
