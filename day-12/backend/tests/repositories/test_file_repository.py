"""FileRepository against the real test database."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import StoredFile
from app.repositories.file import FileRepository


@pytest.fixture
def repo(db) -> FileRepository:
    return FileRepository(db)


@pytest.fixture
def make_file(db):
    def make(owner, **fields) -> StoredFile:
        defaults = {"filename": "a.txt", "content_type": "text/plain", "size": 1}
        file = StoredFile(owner_id=owner.id, **(defaults | fields))
        db.add(file)
        db.commit()
        return file

    return make


def test_add_fills_in_the_id_and_time(repo, db, member):
    file = StoredFile(owner_id=member.id, filename="a.txt", content_type="text/plain", size=1)
    repo.add(file)
    db.flush()
    assert file.id is not None and file.created_at is not None
    assert file.object_name == f"users/{member.id}/{file.id}"
    assert repo.get(file.id) is file


def test_list_is_per_owner_and_newest_first(repo, member, admin, make_file):
    older = make_file(member)
    newer = make_file(member, created_at=older.created_at + timedelta(minutes=1))
    make_file(admin)
    assert repo.list_for_owner(member.id) == [newer, older]


def test_deleting_the_user_deletes_their_rows(db, member, make_file):
    make_file(member)
    db.delete(member)
    db.commit()
    assert db.scalars(select(StoredFile)).all() == []
