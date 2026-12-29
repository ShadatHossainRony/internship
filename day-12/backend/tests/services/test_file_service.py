"""FileService rules, tested directly: a dict-backed repository and a mock storage."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import create_autospec

import pytest

from app.core.exceptions import (
    EmptyFile,
    FileNotFound,
    FileTooLarge,
    StorageUnavailable,
    UnsupportedFileType,
)
from app.services.file import MAX_BYTES, FileService, clean_filename, detect_type
from app.storage.gcs import FileStorage

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class FakeFileRepository:
    def __init__(self) -> None:
        self.rows = {}

    def get(self, file_id):
        return self.rows.get(file_id)

    def list_for_owner(self, owner_id):
        return [file for file in self.rows.values() if file.owner_id == owner_id]

    def add(self, file):
        # As strict as the files_pkey primary key: a dict would silently replace the row (§20).
        if file.id in self.rows:
            raise ValueError(f"duplicate key value violates files_pkey: {file.id}")
        self.rows[file.id] = file


@pytest.fixture
def files() -> FakeFileRepository:
    return FakeFileRepository()


@pytest.fixture
def storage() -> FileStorage:
    return create_autospec(FileStorage, instance=True)


@pytest.fixture
def service(session, files, storage) -> FileService:
    return FileService(session, files, storage)


@pytest.mark.parametrize(
    "data, content_type",
    [
        (PNG, "image/png"),
        (b"\xff\xd8\xff\xe0" + b"\x00" * 16, "image/jpeg"),
        (b"%PDF-1.7\n", "application/pdf"),
        ("plain text, ünïcode".encode(), "text/plain"),
        (b"line one\r\nline\ttwo\n", "text/plain"),
        (b"<script>alert(1)</script>", "text/plain"),  # never served as HTML
        (b"GIF89a\x01\x00\x01\x00\x80\xff", None),
        (b"GIF89a\x01\x00", None),  # valid UTF-8, but no text has a NUL byte
        (b"caf\xe9 au lait", None),  # Latin-1, not UTF-8
        (b"PK\x03\x04\xff\xfe", None),  # a ZIP
    ],
)
def test_the_type_comes_from_the_bytes(data, content_type):
    assert detect_type(data) == content_type


@pytest.mark.parametrize(
    "name, cleaned",
    [
        ("report.pdf", "report.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\notes.txt", "notes.txt"),
        ('bad"name\r\n.txt', "badname.txt"),
        ("  spaced.png  ", "spaced.png"),
        ("", "file"),
        ("a" * 300, "a" * 200),
    ],
)
def test_filenames_are_cleaned(name, cleaned):
    assert clean_filename(name) == cleaned


def test_upload_stores_the_bytes_before_writing_the_row(
    service, session, storage, files, member, caplog
):
    steps = []
    session.commit.side_effect = lambda: steps.append(("commit", len(files.rows)))
    storage.upload.side_effect = lambda *args: steps.append(("upload", len(files.rows)))

    file = service.upload(member, "../photo.png", PNG)

    # The connection goes back to the pool before the slow upload; the row comes after it.
    assert steps == [("commit", 0), ("upload", 0), ("commit", 1)]

    assert (file.owner_id, file.filename, file.content_type, file.size) == (
        member.id,
        "photo.png",
        "image/png",
        len(PNG),
    )
    assert file.object_name == f"users/{member.id}/{file.id}"
    storage.upload.assert_called_once_with(file.object_name, PNG, "image/png")
    assert files.rows == {file.id: file}
    assert f"file_uploaded user={member.id} file={file.id} size={len(PNG)}" in caplog.text


@pytest.mark.parametrize(
    "data, error",
    [
        (b"", EmptyFile),
        (b"a" * (MAX_BYTES + 1), FileTooLarge),
        (b"GIF89a\x01\x00", UnsupportedFileType),
    ],
)
def test_rejected_files_are_never_stored(service, session, storage, files, member, data, error):
    with pytest.raises(error):
        service.upload(member, "x", data)
    storage.upload.assert_not_called()
    session.commit.assert_not_called()
    assert files.rows == {}


def test_exactly_the_limit_is_accepted(service, member):
    assert service.upload(member, "big.txt", b"a" * MAX_BYTES).size == MAX_BYTES


def test_a_failed_upload_writes_no_row(service, session, storage, files, member):
    storage.upload.side_effect = StorageUnavailable()
    with pytest.raises(StorageUnavailable):
        service.upload(member, "photo.png", PNG)
    assert files.rows == {}
    session.commit.assert_called_once()  # only the one that handed the connection back


def test_every_upload_gets_its_own_id(service, storage, member):
    first = service.upload(member, "a.txt", b"a")
    second = service.upload(member, "b.txt", b"b")
    assert first.id != second.id
    assert [c.args[0] for c in storage.upload.call_args_list] == [
        first.object_name,
        second.object_name,
    ]


def test_users_list_only_their_own_files(service, member, admin):
    mine = service.upload(member, "mine.txt", b"mine")
    service.upload(admin, "theirs.txt", b"theirs")
    assert service.list_files(member) == [mine]


def test_the_owner_gets_a_signed_url(service, storage, member, caplog):
    file = service.upload(member, "notes.txt", b"hello")
    storage.signed_url.return_value = "https://signed"

    before = datetime.now(UTC)
    result = service.download_url(member, file.id)
    assert result.url == "https://signed"
    assert (
        before + timedelta(minutes=15)
        <= result.expires_at
        <= datetime.now(UTC) + timedelta(minutes=15)
    )
    storage.signed_url.assert_called_once_with(file.object_name, "notes.txt", timedelta(minutes=15))
    assert f"file_url user={member.id} file={file.id} owner={member.id}" in caplog.text


def test_an_admin_gets_a_url_for_any_file(service, storage, member, admin):
    file = service.upload(member, "notes.txt", b"hello")
    storage.signed_url.return_value = "https://signed"
    assert service.download_url(admin, file.id).url == "https://signed"


def test_other_files_and_unknown_ids_are_not_found(service, storage, member, make_user):
    file = service.upload(member, "notes.txt", b"hello")
    for actor, file_id in ((make_user(), file.id), (member, uuid.uuid4())):
        with pytest.raises(FileNotFound):
            service.download_url(actor, file_id)
    storage.signed_url.assert_not_called()
