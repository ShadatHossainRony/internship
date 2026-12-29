"""The /files routes end to end, on the test database, with a fake Cloud Storage."""

import uuid

import pytest

from app.api.deps import get_file_storage
from app.core.exceptions import ObjectExists, StorageUnavailable
from app.db.models import StoredFile
from app.main import app
from app.services.file import MAX_BYTES

FILES = "/api/v1/files"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class FakeStorage:
    def __init__(self) -> None:
        self.objects = {}
        self.down = False

    def upload(self, name, data, content_type):
        if self.down:
            raise StorageUnavailable()
        if name in self.objects:  # create-only, like the real upload
            raise ObjectExists()
        self.objects[name] = (data, content_type)

    def signed_url(self, name, filename, expires):
        return f"https://storage.example/{name}?expires={int(expires.total_seconds())}"


@pytest.fixture
def storage(client) -> FakeStorage:
    fake = FakeStorage()
    app.dependency_overrides[get_file_storage] = lambda: fake  # cleared by the client fixture
    return fake


def upload(client, headers, data, filename="photo.png", content_type="image/png"):
    return client.post(FILES, files={"file": (filename, data, content_type)}, headers=headers)


def test_upload(client, storage, db, member, auth_headers):
    response = upload(client, auth_headers(member), PNG, filename="../../photo.png")
    assert response.status_code == 201
    body = response.json()
    assert (body["filename"], body["content_type"], body["size"]) == ("photo.png", "image/png", 24)
    assert set(body) == {"id", "filename", "content_type", "size", "created_at"}

    assert storage.objects == {f"users/{member.id}/{body['id']}": (PNG, "image/png")}
    assert db.get(StoredFile, uuid.UUID(body["id"])).owner_id == member.id


def test_the_clients_content_type_is_ignored(client, storage, member, auth_headers):
    response = upload(client, auth_headers(member), b"<h1>hi</h1>", "page.html", "text/html")
    assert response.status_code == 201
    assert response.json()["content_type"] == "text/plain"


@pytest.mark.parametrize(
    "data, status, detail",
    [
        (b"", 400, "File is empty"),
        (b"a" * (MAX_BYTES + 1), 413, "File is larger than 5 MB"),
        (b"GIF89a\x01\x00", 415, "Only PNG, JPEG, PDF and plain text files are accepted"),
    ],
)
def test_rejected_uploads(client, storage, member, auth_headers, data, status, detail):
    response = upload(client, auth_headers(member), data)
    assert (response.status_code, response.json()) == (status, {"detail": detail})
    assert storage.objects == {}
    assert client.get(FILES, headers=auth_headers(member)).json() == []


def test_storage_down_is_a_503_and_saves_nothing(client, storage, member, auth_headers):
    storage.down = True
    response = upload(client, auth_headers(member), PNG)
    assert (response.status_code, response.json()) == (
        503,
        {"detail": "File storage is unavailable"},
    )
    assert client.get(FILES, headers=auth_headers(member)).json() == []


def test_an_existing_object_is_a_409_and_saves_nothing(client, storage, member, auth_headers):
    first = upload(client, auth_headers(member), PNG).json()
    taken = f"users/{member.id}/{first['id']}"
    # The next upload gets the same object name, as with the bug in §20.
    storage.upload = lambda name, data, content_type: FakeStorage.upload(
        storage, taken, data, content_type
    )
    response = upload(client, auth_headers(member), b"other bytes", "other.txt")
    assert (response.status_code, response.json()) == (
        409,
        {"detail": "A stored file already has this name"},
    )
    assert storage.objects[taken] == (PNG, "image/png")
    assert len(client.get(FILES, headers=auth_headers(member)).json()) == 1


def test_upload_needs_a_token_and_a_file(client, storage, member, auth_headers):
    assert client.post(FILES, files={"file": ("a.txt", b"hi")}).status_code == 401
    assert client.post(FILES, headers=auth_headers(member)).status_code == 422


def test_users_list_only_their_own_files(client, storage, member, admin, auth_headers):
    first = upload(client, auth_headers(member), b"first", "first.txt").json()
    second = upload(client, auth_headers(member), b"second", "second.txt").json()
    upload(client, auth_headers(admin), b"admin's", "admin.txt")

    # Only ownership here: both rows share one now() inside the test transaction, so their order
    # is decided by the id. test_file_repository.py checks the order with explicit times.
    response = client.get(FILES, headers=auth_headers(member))
    assert {file["id"] for file in response.json()} == {first["id"], second["id"]}


def test_download_url(client, storage, member, admin, make_user, auth_headers):
    file_id = upload(client, auth_headers(member), b"hello", "notes.txt").json()["id"]
    url = f"{FILES}/{file_id}/url"

    response = client.get(url, headers=auth_headers(member))
    assert response.status_code == 200
    assert (
        response.json()["url"] == f"https://storage.example/users/{member.id}/{file_id}?expires=900"
    )
    assert set(response.json()) == {"url", "expires_at"}

    assert client.get(url, headers=auth_headers(admin)).status_code == 200
    stranger = client.get(url, headers=auth_headers(make_user()))
    assert (stranger.status_code, stranger.json()) == (404, {"detail": "File not found"})
    assert (
        client.get(f"{FILES}/{uuid.uuid4()}/url", headers=auth_headers(member)).status_code == 404
    )
    assert client.get(f"{FILES}/not-a-uuid/url", headers=auth_headers(member)).status_code == 422


def test_the_storage_is_built_once_from_the_settings(monkeypatch):
    built = []
    monkeypatch.setattr(
        "app.api.deps.FileStorage", lambda bucket, public_url: built.append((bucket, public_url))
    )
    get_file_storage.cache_clear()
    get_file_storage()
    get_file_storage()
    get_file_storage.cache_clear()
    assert built == [("user-files", None)]
