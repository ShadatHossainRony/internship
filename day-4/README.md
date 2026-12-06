# Day 4: SQLAlchemy 2.0

CRUD operations for the Day 3 task tracker schema, written with SQLAlchemy 2.0 only (no web framework).

## Setup

Requirements:

- The PostgreSQL container from Day 3 is running.
- `day-3/schema.sql` has been run in the `task_tracker` database. The models map to those existing tables; they do not create them.

```bash
cd day-4
uv sync                          # creates .venv with SQLAlchemy 2.0, psycopg 3, pytest, ruff
uv run python -m tracker.main    # runs every CRUD step and prints the SQL
uv run pytest -q                 # runs the tests
uv run ruff check . && uv run ruff format --check .
```

The connection string defaults to the local container. Override it with an environment variable:

```bash
DATABASE_URL="postgresql+psycopg://user:password@host:5432/dbname" uv run pytest
```

## Structure

| File | Contents |
|------|----------|
| `tracker/db.py` | `create_engine(..., echo=True)` and the `SessionLocal` session factory |
| `tracker/models.py` | 7 declarative models with `Mapped[...]`, `mapped_column()` and `relationship(back_populates=...)` |
| `tracker/crud.py` | create, read, update and delete functions |
| `tracker/main.py` | demo of each step, including an N+1 example and its eager-loading fix |
| `tests/test_crud.py` | CRUD, cascade, rollback, eager-loading and detached-instance tests |

## Notes

### Engine and Session

- The **Engine** manages the connection pool and talks to the database. Create one per application.
- A **Session** is a unit of work. It tracks loaded and new objects and holds one transaction at a time.
- `sessionmaker(engine)` is a factory that creates sessions with the same settings.

```python
with SessionLocal() as session:          # read-only work; closed at the end
    task = session.get(Task, task_id)

with SessionLocal.begin() as session:    # commits at the end, rolls back on an exception
    session.add(User(email="a@example.com", full_name="A"))
```

### Unit of Work, flush and commit

- The session records every change made to its objects. Nothing is sent until a **flush**.
- `flush()` sends the pending INSERT, UPDATE and DELETE statements but does **not** commit. They can still be rolled back. `create_user` flushes so that the generated `id` is available.
- `commit()` flushes and then commits the transaction.
- After a commit, all objects are **expired**: their attributes are reloaded the next time they are accessed.

### 2.0-style queries

| Task | 2.0 style | Legacy (avoid) |
|------|-----------|----------------|
| By primary key | `session.get(Task, id)` | `session.query(Task).get(id)` |
| Filtered list | `session.scalars(select(Task).where(...))` | `session.query(Task).filter(...)` |
| One row | `session.scalars(stmt).one()` / `.first()` | `query.one()` |

### Relationships

- `relationship(back_populates="...")` is declared on **both** sides, so changing one side updates the other in Python.
- `cascade="all, delete-orphan"` on `Project.tasks` means deleting a project deletes its tasks.
- `passive_deletes=True` leaves that work to the database's `ON DELETE CASCADE` instead of loading every child first.

### Loading strategies

| Strategy | SQL | Use when |
|----------|-----|----------|
| `lazy="select"` (default) | one extra SELECT the first time the attribute is accessed | the relationship is rarely used |
| `selectinload` | one extra `SELECT ... WHERE id IN (...)` for **all** parents | one-to-many collections |
| `joinedload` | `LEFT OUTER JOIN` in the same query | many-to-one (e.g. `Task.assignee`) |
| `raiseload` | raises an error instead of loading | to catch accidental lazy loads |

## What NOT to Do

### N+1 queries

Looping over parents and touching a lazy relationship runs **1 query for the parents + 1 per parent**:

```python
for project in session.scalars(select(Project)):   # 1 query
    print(len(project.tasks))                      # +1 query for EACH project
```

Expected SQL log: one `SELECT ... FROM projects`, then a separate `SELECT ... FROM tasks WHERE ... = %(param_1)s` for each project.

Fix: load all children up front (`get_projects_with_tasks` in `crud.py`):

```python
select(Project).options(selectinload(Project.tasks).joinedload(Task.assignee))
```

Expected SQL log: one `SELECT ... FROM projects`, then a single `SELECT ... FROM tasks LEFT OUTER JOIN users ... WHERE tasks.project_id IN (...)`. Two queries in total, however many projects there are.

### DetachedInstanceError

When a session closes, its objects become **detached**. Accessing a relationship that was not loaded then fails, because there is no session to run the query:

```python
with SessionLocal() as session:
    project = session.get(Project, project_id)
project.tasks   # DetachedInstanceError
```

Fix: eager-load everything needed after the `with` block, or keep the work inside it. Also, store plain values such as ids before a `SessionLocal.begin()` block ends, because committed objects are expired (see `main.py`).

### Session leaks

A session that is never closed keeps its connection out of the pool. Always open sessions with `with`, so they are closed even when an exception happens:

```python
session = SessionLocal()          # leaks if an exception happens before close()
with SessionLocal() as session:   # always closed
```

## Task Checklist

| Requirement | Where |
|-------------|-------|
| Engine with `echo=True` + `sessionmaker` | `tracker/db.py` |
| Declarative models with `Mapped` / `mapped_column` | `tracker/models.py` |
| Bidirectional relationships with `back_populates` | `tracker/models.py` |
| Create single records and parent-child graphs | `create_user`, `create_project_with_tasks` |
| Read by primary key and filtered with `select()` | `get_task`, `list_open_tasks` |
| Read with eager loading, no N+1 | `get_projects_with_tasks`; compare both loops in `main.py` |
| Update through the unit of work | `complete_task` |
| Delete with cascade | `delete_project`; `test_delete_project_cascades_to_tasks` |
| Automatic rollback on exception | `test_exception_rolls_back_transaction` |
| No DetachedInstanceError | `test_eager_loaded_tasks_work_after_session_closes`, `test_lazy_loading_after_session_closes_raises` |
| No session leaks | every session is opened with `with` |

## Resources

- [SQLAlchemy 2.0 Unified Tutorial](https://docs.sqlalchemy.org/en/20/tutorial/)
- [Relationship Loading Techniques](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html)
- [Session Basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
- [FAQ: Performance](https://docs.sqlalchemy.org/en/20/faq/performance.html)
- ArjanCodes, "SQLAlchemy 2.0" (YouTube)
