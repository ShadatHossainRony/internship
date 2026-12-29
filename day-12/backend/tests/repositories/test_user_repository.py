"""UserRepository against the real test database: the SQL, defaults and constraints."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import Project, ProjectMember, User
from app.repositories.user import UserRepository


@pytest.fixture
def repo(db) -> UserRepository:
    return UserRepository(db)


@pytest.fixture
def new_user(password_hash) -> User:
    return User(email="new@example.com", username="new", full_name="N", password_hash=password_hash)


def test_get(repo, member):
    assert repo.get(member.id) is member
    assert repo.get(uuid.uuid4()) is None


def test_get_by_email_matches_the_stored_lowercase_email(repo, member):
    assert repo.get_by_email(member.email) is member
    assert repo.get_by_email(member.email.upper()) is None
    assert repo.get_by_email("nobody@example.com") is None


def test_list_is_ordered_by_creation_and_paged(repo, member, make_user):
    # now() is the transaction's start time, so all rows of one test share it unless set.
    later = [make_user(created_at=member.created_at + timedelta(minutes=m)) for m in (3, 1, 2)]
    ordered = [member, later[1], later[2], later[0]]
    assert repo.list(0, 10) == ordered
    assert repo.list(1, 2) == ordered[1:3]


def test_list_breaks_ties_by_id(repo, make_user):
    # Three users with the same created_at (this test's now()). Ordered by id, a page always
    # holds the same rows, so paging can't show a user twice or skip one.
    users = [make_user() for _ in range(3)]
    assert repo.list(0, 10) == sorted(users, key=lambda user: user.id)


def test_owns_projects(repo, db, member, admin):
    db.add(Project(code="P-1", name="Project", owner_id=admin.id))
    db.commit()
    assert repo.owns_projects(admin.id)
    assert not repo.owns_projects(member.id)


def test_add_fills_in_the_database_defaults(repo, db, new_user):
    repo.add(new_user)
    db.flush()
    assert new_user.id.version == 7
    assert new_user.role == "member"
    assert new_user.created_at is not None and new_user.deleted_at is None


def test_add_leaves_the_commit_to_the_caller(repo, db, new_user):
    repo.add(new_user)
    db.flush()
    db.rollback()
    assert repo.get_by_email("new@example.com") is None


def test_email_is_unique(repo, db, member, new_user):
    new_user.email = member.email
    repo.add(new_user)
    with pytest.raises(IntegrityError, match="uq_users_email"):
        db.flush()
    db.rollback()


def test_deleting_a_project_member_removes_their_memberships(repo, db, member, admin):
    """Regression (Day 6): this delete returned 500 before User.memberships had passive_deletes."""
    project = Project(code="P-1", name="Project", owner_id=admin.id)
    project.members.append(ProjectMember(user_id=member.id))
    db.add(project)
    db.commit()

    repo.delete(member)
    db.commit()
    assert db.scalars(select(ProjectMember)).all() == []


def test_project_owner_cant_be_deleted_by_the_database(repo, db, admin):
    db.add(Project(code="P-1", name="Project", owner_id=admin.id))
    db.commit()
    repo.delete(admin)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
