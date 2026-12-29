"""Run each CRUD step against task_tracker. Watch the SQL printed by echo=True."""

from sqlalchemy import select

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
from tracker.models import Project, User


def main() -> None:
    print("\n--- Create: user, then a project with tasks in one transaction")
    with SessionLocal.begin() as session:
        owner = create_user(session, "demo@example.com", "Demo User")
        project = create_project_with_tasks(
            session, owner, "DEMO", "Demo project", ["Write models", "Write CRUD", "Write tests"]
        )
        # Save the ids: the objects expire when the transaction commits.
        owner_id, project_id, task_id = owner.id, project.id, project.tasks[0].id

    print("\n--- Read: by primary key, then filtered")
    with SessionLocal() as session:
        print(get_task(session, task_id).title)
        print([task.title for task in list_open_tasks(session, project_id)])

    print("\n--- N+1: lazy loading runs one extra SELECT per project")
    with SessionLocal() as session:
        for project in session.scalars(select(Project)):
            print(project.code, len(project.tasks))

    print("\n--- Eager loading: 2 queries in total, usable after the session closes")
    with SessionLocal() as session:
        projects = get_projects_with_tasks(session)
    for project in projects:
        print(project.code, [task.title for task in project.tasks])

    print("\n--- Update")
    with SessionLocal.begin() as session:
        complete_task(session, task_id)

    print("\n--- Delete: the project's tasks and members are removed by cascade")
    with SessionLocal.begin() as session:
        delete_project(session, project_id)
    with SessionLocal.begin() as session:
        session.delete(session.get(User, owner_id))


if __name__ == "__main__":
    main()
