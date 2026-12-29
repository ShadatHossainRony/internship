"""CRUD functions. Each one takes a Session; the caller decides the transaction."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from tracker.models import Project, ProjectMember, Task, User


def create_user(session: Session, email: str, full_name: str) -> User:
    user = User(email=email, full_name=full_name)
    session.add(user)
    session.flush()  # sends the INSERT now, so user.id is available
    return user


def create_project_with_tasks(
    session: Session, owner: User, code: str, name: str, task_titles: list[str]
) -> Project:
    project = Project(code=code, name=name, owner=owner)
    project.members.append(ProjectMember(user=owner, role="owner"))
    project.tasks = [Task(title=title, reporter=owner) for title in task_titles]
    session.add(project)  # the members and tasks are added with it
    session.flush()
    return project


def get_task(session: Session, task_id: uuid.UUID) -> Task | None:
    return session.get(Task, task_id)


def list_open_tasks(session: Session, project_id: uuid.UUID) -> list[Task]:
    stmt = (
        select(Task)
        .where(Task.project_id == project_id)
        .where(Task.status.not_in(["done", "cancelled"]))
        .where(Task.deleted_at.is_(None))
        .order_by(Task.created_at)
    )
    return list(session.scalars(stmt))


def get_projects_with_tasks(session: Session) -> list[Project]:
    # 1 query for projects + 1 for all their tasks (assignees joined in), instead of N+1.
    stmt = (
        select(Project)
        .where(Project.deleted_at.is_(None))
        .options(selectinload(Project.tasks).joinedload(Task.assignee))
    )
    return list(session.scalars(stmt))


def complete_task(session: Session, task_id: uuid.UUID) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise ValueError(f"Task {task_id} not found")
    # The session tracks these changes and writes them on commit (unit of work).
    task.status = "done"
    task.completed_at = datetime.now(UTC)
    return task


def delete_project(session: Session, project_id: uuid.UUID) -> None:
    project = session.get(Project, project_id)
    if project is not None:
        session.delete(project)
