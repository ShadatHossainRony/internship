import pytest
from sqlalchemy import select
from sqlalchemy.orm.exc import DetachedInstanceError

from tracker.crud import (
    complete_task,
    create_project_with_tasks,
    create_user,
    delete_project,
    get_projects_with_tasks,
    get_task,
    list_open_tasks,
)
from tracker.db import SessionLocal
from tracker.models import Project, Task, User


@pytest.fixture
def ids():
    """Create a test user and project, and remove them after the test."""
    with SessionLocal.begin() as session:
        owner = create_user(session, "pytest@example.com", "Pytest User")
        project = create_project_with_tasks(session, owner, "PYTEST", "Test", ["First", "Second"])
        ids = {"user": owner.id, "project": project.id, "task": project.tasks[0].id}

    yield ids

    with SessionLocal.begin() as session:
        delete_project(session, ids["project"])
    with SessionLocal.begin() as session:
        session.delete(session.get(User, ids["user"]))


def test_create_and_get(ids):
    with SessionLocal() as session:
        task = get_task(session, ids["task"])
        assert task.title == "First"
        assert task.project.code == "PYTEST"


def test_update_task(ids):
    with SessionLocal.begin() as session:
        complete_task(session, ids["task"])

    with SessionLocal() as session:
        task = get_task(session, ids["task"])
        assert task.status == "done"
        assert task.completed_at is not None


def test_list_open_tasks(ids):
    with SessionLocal.begin() as session:
        complete_task(session, ids["task"])

    with SessionLocal() as session:
        titles = [task.title for task in list_open_tasks(session, ids["project"])]
    assert titles == ["Second"]


def test_eager_loaded_tasks_work_after_session_closes(ids):
    with SessionLocal() as session:
        projects = get_projects_with_tasks(session)

    project = next(p for p in projects if p.id == ids["project"])
    assert len(project.tasks) == 2


def test_lazy_loading_after_session_closes_raises(ids):
    with SessionLocal() as session:
        project = session.get(Project, ids["project"])

    with pytest.raises(DetachedInstanceError):
        len(project.tasks)


def test_delete_project_cascades_to_tasks(ids):
    with SessionLocal.begin() as session:
        delete_project(session, ids["project"])

    with SessionLocal() as session:
        assert session.get(Project, ids["project"]) is None
        assert session.get(Task, ids["task"]) is None


def test_exception_rolls_back_transaction():
    with pytest.raises(RuntimeError), SessionLocal.begin() as session:
        create_user(session, "rollback@example.com", "Rollback User")
        raise RuntimeError("something went wrong mid-operation")

    with SessionLocal() as session:
        user = session.scalars(select(User).where(User.email == "rollback@example.com")).first()
    assert user is None
