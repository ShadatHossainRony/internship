# Day 5: Database Migrations with Alembic

Alembic migrations for the Day 4 task tracker models, applied to a separate database, `task_tracker_alembic`.

## Setup

Requirements: the PostgreSQL container from Day 3 is running.

```bash
# 1. Create an empty database for the migrations
PGPASSWORD=admin_password psql -h localhost -U postgres_admin -d postgres \
  -c "CREATE DATABASE task_tracker_alembic;"

# 2. Install and apply every migration
cd day-5
uv sync
uv run alembic upgrade head
uv run alembic current        # 0f7e3c0c0d8b (head)
```

## Structure

| File | Contents |
|------|----------|
| `alembic.ini` | database URL, file name template, ruff post-write hooks, logging |
| `migrations/env.py` | connects to the database; `target_metadata = Base.metadata` enables autogenerate |
| `migrations/script.py.mako` | template for new revision files |
| `migrations/versions/` | the three revision files |
| `tracker/models.py` | Day 4 models, changed for migrations 2 and 3 |

## Notes

### Why migrations exist

- The database schema changes over time, just like the code. Migrations put those changes in **version control**, next to the code that needs them.
- Every environment (local, CI, staging, production) applies the **same changes in the same order**, so the databases stay in sync.
- Each change can be **reviewed** in a pull request and **reverted** with a downgrade.
- `Base.metadata.create_all()` is not enough: it only creates missing tables and never alters an existing one. It cannot add a column, rename anything or move data.

### How Alembic works

- Each migration is a **revision** file with an `upgrade()` and a `downgrade()` function.
- Each revision stores its own id (`revision`) and its parent's id (`down_revision`). Together they form a chain:

  ```
  <base> -> 7a1669c7fcf9 -> fa1c991ee904 -> 0f7e3c0c0d8b (head)
  ```

- **base** is an empty database; **head** is the latest revision.
- Alembic records the current revision in the table `alembic_version` (one row, one column). `upgrade` and `downgrade` read it to know which revisions to run.
- PostgreSQL supports **transactional DDL**, so each migration runs inside a transaction. If it fails, every statement in it is rolled back and `alembic_version` is not changed (see Migration 3).

| File | Role |
|------|------|
| `alembic.ini` | config read by the `alembic` command |
| `env.py` | runs on every command; creates the engine and calls the migrations |
| `script.py.mako` | Mako template used by `alembic revision` |

### Commands

| Command | Purpose |
|---------|---------|
| `alembic init migrations` | create the migration environment |
| `alembic revision -m "msg"` | new empty revision, written by hand |
| `alembic revision --autogenerate -m "msg"` | new revision from the difference between the models and the database |
| `alembic upgrade head` | apply all pending revisions |
| `alembic upgrade +1` | apply the next revision |
| `alembic downgrade -1` | revert the last revision |
| `alembic downgrade base` | revert everything |
| `alembic downgrade fa1c` | go to a specific revision (a unique prefix is enough) |
| `alembic current` | revision the database is at |
| `alembic history` | list of all revisions |
| `alembic heads` | latest revision(s); more than one means the history has branched |
| `alembic check` | fail if the models and the database differ |
| `alembic stamp head` | set `alembic_version` without running anything (for an existing database) |
| `alembic upgrade A:B --sql` | print the SQL instead of running it (offline mode) |

### Revision generation

**Manual** (`alembic revision`): an empty `upgrade()` / `downgrade()` to fill in with `op.*` calls. Used for data migrations and for anything autogenerate does not see.

**Autogenerate** (`--autogenerate`): compares `target_metadata` (the models) with the database and writes the `op.*` calls for the difference. It is a draft, not a finished migration.

| Autogenerate detects | Autogenerate does not detect |
|----------------------|------------------------------|
| tables added or removed | table or column renames (seen as drop + add, which loses data) |
| columns added or removed | unnamed constraints (rendered with name `None`) |
| nullable changes | new values in an existing PostgreSQL enum |
| indexes, unique constraints, foreign keys | CHECK and PRIMARY KEY constraint changes |
| column type changes | triggers, functions, views, sequences |
| server default changes (only with `compare_server_default=True`) | Python-side `default=` values (they never reach the database) |

### Migration review

Read every generated file before applying it. Checklist:

- Does `upgrade()` do only what was intended, and nothing else?
- Is `downgrade()` the exact reverse, in reverse order?
- Are there renames that came out as drop + add?
- Does every constraint and index have a name?
- Does a new NOT NULL column work on a table that already has rows?
- Are the enum types created in `upgrade()` dropped in `downgrade()`?
- Are the types correct? `Mapped[str]` becomes `VARCHAR` without a length.
- `default="todo"` in a model is applied by SQLAlchemy only. Use `server_default` if the database should have the default.
- Preview the SQL with `alembic upgrade <from>:<to> --sql`.

Problems found in this repo's generated files are described in the Hands-On Log below.

### Upgrade and downgrade

- `upgrade` runs the `upgrade()` functions from the current revision to the target, oldest first. `downgrade` runs `downgrade()` functions, newest first.
- Targets can be absolute (`head`, `base`, a revision id) or relative (`+1`, `-2`).
- A downgrade can **lose data**: dropping a column drops its values, and `downgrade base` drops every table with all its rows.
- Test the downgrade right after writing a migration, while the change is still small.

### Data migrations

A schema migration changes structure. A data migration changes rows: filling a new column, splitting a column, fixing values.

Adding a required column to a table that already has rows takes three steps:

```python
op.add_column("users", sa.Column("username", sa.String(), nullable=True))  # 1. nullable
op.execute("UPDATE users SET username = split_part(email, '@', 1)")  # 2. fill
op.alter_column("users", "username", nullable=False)  # 3. NOT NULL
```

Rules:

- **Do not import ORM models** in a migration. The models will change later and the old migration will break. Use plain SQL with `op.execute()`, or a lightweight table defined inside the migration:

  ```python
  users = sa.table("users", sa.column("email", sa.String), sa.column("username", sa.String))
  op.execute(users.update().values(username=sa.func.split_part(users.c.email, "@", 1)))
  ```

- Use `op.bulk_insert(table, rows)` to insert seed rows.
- On large tables, update in batches to avoid long locks.
- Some data changes cannot be reversed (e.g. merging two columns). Write what `downgrade()` can and cannot restore.

### Branches and merging

If two developers each create a revision from the same head, the history has two heads and `alembic upgrade head` fails. `alembic heads` shows both. Fix:

```bash
alembic merge heads -m "merge"   # new revision whose down_revision is a tuple of both heads
```

### Common mistakes

| Mistake | Result | Do instead |
|---------|--------|------------|
| Applying autogenerate output without reading it | missing or wrong changes reach production | review every file |
| Editing a migration that was already applied elsewhere | databases disagree with the history | create a new revision |
| Unnamed constraints | `drop_constraint(None, ...)` fails | name them, or set a `naming_convention` on `MetaData` |
| Adding a NOT NULL column to a filled table | `NotNullViolation` | nullable → backfill → NOT NULL, or a `server_default` |
| Renaming a column in the model only | autogenerate drops and re-adds it; data lost | `op.alter_column(..., new_column_name=...)` by hand |
| Importing app models in migrations | old migrations break when models change | `op.execute()` or `sa.table()` |
| Not dropping enum types in `downgrade()` | the next `upgrade` fails: type already exists | `op.execute("DROP TYPE ...")` |
| Mixing `create_all()` with Alembic | tables exist that Alembic does not know about | only migrations change the schema; `stamp` an existing database |
| Never running `downgrade` | rollback fails when it is needed | test downgrade and upgrade again |
| `CREATE INDEX` on a large table | writes blocked while it builds | `postgresql_concurrently=True` inside `op.get_context().autocommit_block()` |
| Deleting old revision files | the chain breaks | keep them; squash only with care |

## Hands-On Log

### Environment

```bash
cd day-5                             # pyproject.toml written like Day 4
uv add alembic "psycopg[binary]" "sqlalchemy>=2.0,<2.1"
uv add --dev ruff
uv run alembic init migrations       # generic template
```

Changes after `init`:

- `alembic.ini`
  - `sqlalchemy.url = postgresql+psycopg://postgres_admin:admin_password@localhost:5432/task_tracker_alembic`
  - `file_template` with a date prefix, so files sort by creation time
  - post-write hooks: `ruff format` and `ruff check --fix` run on every new revision file
- `migrations/env.py`: `from tracker.models import Base` and `target_metadata = Base.metadata`
- `migrations/script.py.mako`: `Union[...]` replaced with `str | Sequence[str] | None` so ruff passes
- `tracker/models.py`: copied from Day 4, with `ondelete="CASCADE"` / `"SET NULL"` added to the foreign keys. In Day 4 the tables came from `schema.sql`; now they are created from the models, so the models must hold these rules.

### Migration 1: initial tables

```bash
uv run alembic revision --autogenerate -m "create initial tables"
```

Generated `7a1669c7fcf9`: 7 `op.create_table` calls (the 3 enum types are created with them) and 7 `op.drop_table` calls.

**Review fix:** `drop_table` does not drop enum types. Without a fix, `downgrade base` followed by `upgrade head` fails with "type task_status already exists". Added to `downgrade()`:

```python
op.execute("DROP TYPE task_status, task_priority, project_role")
```

```bash
uv run alembic upgrade head
psql ... -c '\dt' -c '\dT'           # 7 tables + alembic_version, 3 enum types
uv run alembic downgrade base        # 1 table (alembic_version), 0 enum types
uv run alembic upgrade head
uv run alembic check                 # No new upgrade operations detected.
```

### Migration 2: modify the schema (constraints and index)

Model changes:

```python
email: Mapped[str] = mapped_column(unique=True)  # User
code: Mapped[str] = mapped_column(unique=True)  # Project
__table_args__ = (Index("ix_tasks_project_id_status", "project_id", "status"),)  # Task
```

```bash
uv run alembic revision --autogenerate -m "add unique constraints and task status index"
```

Autogenerate warned:

```
UserWarning: Autogenerate rendered a drop_constraint() directive for an unnamed constraint
on table 'users'; the migration will fail unless a constraint name is added to the directive.
```

**Review fix:** replaced `None` with `uq_users_email` and `uq_projects_code` in both `upgrade()` and `downgrade()`.

```bash
uv run alembic upgrade head
psql ... -c '\d users'               # "uq_users_email" UNIQUE CONSTRAINT, btree (email)
psql ... -c '\di ix_tasks*'          # ix_tasks_project_id_status
uv run alembic check                 # No new upgrade operations detected.
```

### Migration 3: data migration (username)

Two users were inserted first, so the table has existing rows:

```sql
INSERT INTO users (email, full_name) VALUES ('alice@example.com', 'Alice'), ('bob@example.com', 'Bob');
```

Model change: `username: Mapped[str]` on `User`.

```bash
uv run alembic revision --autogenerate -m "add username to users"
```

Generated:

```python
op.add_column("users", sa.Column("username", sa.String(), nullable=False))
```

Running it unchanged failed, and the transaction was rolled back (`alembic current` stayed at `fa1c991ee904`):

```
psycopg.errors.NotNullViolation: column "username" of relation "users" contains null values
```

**Review fix:** rewrote `upgrade()` as the three steps from [Data migrations](#data-migrations).

```bash
uv run alembic upgrade head
psql ... -c "SELECT email, username FROM users"
```

```
       email       | username
-------------------+----------
 alice@example.com | alice
 bob@example.com   | bob
```

### Rollback

```bash
uv run alembic downgrade -1
# Running downgrade 0f7e3c0c0d8b -> fa1c991ee904, add username to users
uv run alembic current               # fa1c991ee904
# users columns: id, email, full_name, created_at, updated_at, deleted_at

uv run alembic upgrade head
# Running upgrade fa1c991ee904 -> 0f7e3c0c0d8b, add username to users
# username filled again: alice, bob
```

Full round trip, `downgrade base` then `upgrade head`, also runs cleanly. It drops every row, including Alice and Bob.

Offline SQL for migration 2:

```bash
uv run alembic upgrade 7a1669c7fcf9:fa1c991ee904 --sql
```

```sql
ALTER TABLE projects ADD CONSTRAINT uq_projects_code UNIQUE (code);
CREATE INDEX ix_tasks_project_id_status ON tasks (project_id, status);
ALTER TABLE users ADD CONSTRAINT uq_users_email UNIQUE (email);
UPDATE alembic_version SET version_num='fa1c991ee904' WHERE alembic_version.version_num = '7a1669c7fcf9';
```

### Final history

```
$ uv run alembic history
fa1c991ee904 -> 0f7e3c0c0d8b (head), add username to users
7a1669c7fcf9 -> fa1c991ee904, add unique constraints and task status index
<base> -> 7a1669c7fcf9, create initial tables
```

## Task Checklist

| Requirement | Where |
|-------------|-------|
| Three migrations against the Day 4 schema, inspected and applied with `alembic upgrade` | `migrations/versions/`; Migrations 1–3 above |
| Modify the schema, generate a revision, verify file and database | Migration 2 (constraints, index); Migration 3 (column) |
| Roll back with `alembic downgrade`, verify, re-apply | [Rollback](#rollback) |
| Data migration | Migration 3 |

## Resources

- [Alembic Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
- [Auto Generating Migrations](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
- [Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html)
- [The Importance of Naming Constraints](https://alembic.sqlalchemy.org/en/latest/naming.html)
- [Working with Branches](https://alembic.sqlalchemy.org/en/latest/branches.html)
- Very Academy, "Alembic Migrations" (YouTube)
