# Day 3: PostgreSQL

**Focus areas:** normalization, indexes, joins, constraints, transactions, foreign keys, UUID vs integer IDs, timestamps and soft delete, together with how PostgreSQL works internally and how it scales: indexing internals, query planning, MVCC, partitioning, sharding and connection pooling.

**Files in this directory**

| File | Contents |
|------|----------|
| `README.md` | These notes, the setup steps and example queries |
| `schema.sql` | DDL for the task tracker database |

## Contents

1. [Environment Setup](#1-environment-setup)
2. [Relational Databases and SQL](#2-relational-databases-and-sql)
3. [PostgreSQL Architecture](#3-postgresql-architecture)
4. [Data Modeling and Normalization](#4-data-modeling-and-normalization)
5. [Keys and Constraints](#5-keys-and-constraints)
6. [UUID vs Integer IDs](#6-uuid-vs-integer-ids)
7. [Data Types and Timestamps](#7-data-types-and-timestamps)
8. [Soft Delete](#8-soft-delete)
9. [Joins](#9-joins)
10. [Indexing](#10-indexing)
11. [Query Planning and EXPLAIN](#11-query-planning-and-explain)
12. [Transactions and Concurrency](#12-transactions-and-concurrency)
13. [MVCC, VACUUM and WAL](#13-mvcc-vacuum-and-wal)
14. [Algorithms Used in Databases](#14-algorithms-used-in-databases)
15. [Partitioning](#15-partitioning)
16. [Replication and Sharding](#16-replication-and-sharding)
17. [Connection Pooling](#17-connection-pooling)
18. [Cursors and Large Values (TOAST)](#18-cursors-and-large-values-toast)
19. [Security](#19-security)
20. [Task Tracker Schema](#20-task-tracker-schema)
21. [Example Queries](#21-example-queries)
22. [psql Cheat Sheet](#22-psql-cheat-sheet)
23. [Study Resources](#23-study-resources)

---

## 1. Environment Setup

### 1.1 Run PostgreSQL 18 in Docker

```bash
sudo docker pull postgres:18

sudo docker run -d \
  --name postgres \
  -e POSTGRES_USER=postgres_admin \
  -e POSTGRES_PASSWORD=admin_password \
  -p 5432:5432 \
  -v pgdata:/var/lib/postgresql \
  postgres:18
```

| Option | Purpose |
|--------|---------|
| `-d` | run the container in the background |
| `--name postgres` | container name used by later commands |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | superuser created on first start; a database with the same name as the user is created as well |
| `-p 5432:5432` | publish the container's port 5432 on the host |
| `-v pgdata:/var/lib/postgresql` | store data in the named volume `pgdata`, so it survives container removal |

> From version 18, the official image keeps its data under `/var/lib/postgresql/18/docker` and expects the volume at `/var/lib/postgresql`. Older guides mount `/var/lib/postgresql/data`, which is the location used up to version 17.

> These credentials are for local development only. Section [19](#19-security) explains why a database should never be reachable from the internet with a weak password.

### 1.2 Verify the server is running

```bash
sudo docker ps --filter name=postgres
sudo docker logs postgres 2>&1 | tail -3        # "database system is ready to accept connections"
sudo docker exec postgres pg_isready -U postgres_admin
# /var/run/postgresql:5432 - accepting connections
```

Open a `psql` shell inside the container and create the task tracker database:

```bash
sudo docker exec -it postgres psql -U postgres_admin
```

```sql
SELECT version();
CREATE DATABASE task_tracker;
\l                -- list databases
\c task_tracker   -- connect to it
\q                -- quit
```

The host also has the `psql` 18 client, so the same connection works without entering the container:

```bash
psql -h localhost -p 5432 -U postgres_admin -d task_tracker
```

Container lifecycle:

```bash
sudo docker stop postgres      # stop (data is kept)
sudo docker start postgres     # start again
sudo docker rm -f postgres     # remove the container (the pgdata volume remains)
sudo docker volume rm pgdata   # delete the data permanently
```

### 1.3 Connect with DBeaver

1. **Database → New Database Connection → PostgreSQL → Next.**
2. Fill in the **Main** tab:

   | Field | Value |
   |-------|-------|
   | Host | `localhost` |
   | Port | `5432` |
   | Database | `task_tracker` |
   | Authentication | Database Native |
   | Username | `postgres_admin` |
   | Password | `admin_password` |

3. Click **Test Connection**. On first use DBeaver offers to download the PostgreSQL JDBC driver; accept it.
4. Click **Finish**. The connection appears in the **Database Navigator**.

### 1.4 Run the DDL by hand

1. Select the `task_tracker` connection and open **SQL Editor → New SQL script** (`Ctrl+]`).
2. Paste the contents of [`schema.sql`](schema.sql).
3. Run it with **Execute SQL Script** (`Alt+X`). `Ctrl+Enter` runs only the statement under the cursor, which is useful for running the DDL one statement at a time.
4. Refresh the navigator (`F5`) and open **task_tracker → Schemas → public → Tables**.

Verify from SQL:

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;
-- comments, labels, project_members, projects, task_labels, tasks, users

SELECT indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;
```

To start over, drop and recreate the database while connected to a different database (for example `postgres_admin`). `DROP DATABASE` fails while other sessions, such as a DBeaver editor, are still connected to `task_tracker`.

```sql
DROP DATABASE task_tracker;
CREATE DATABASE task_tracker;
```

---

## 2. Relational Databases and SQL

A **relational database** stores data in **tables** (relations). Each table has typed **columns** (attributes) and **rows** (tuples). Relationships are expressed through matching key values rather than through pointers. **SQL** is the declarative language used to define and query the data: a query states *what* result is wanted, and the database decides *how* to compute it.

**PostgreSQL** is an open-source object-relational database known for standards compliance, strong correctness guarantees, extensibility (custom types, functions, index methods and extensions such as PostGIS) and a rich feature set: JSONB, full-text search, window functions, CTEs, partitioning and logical replication.

### ACID

| Property | Guarantee | How PostgreSQL provides it |
|----------|-----------|----------------------------|
| **Atomicity** | A transaction applies completely or not at all | rollback discards the transaction's row versions |
| **Consistency** | Every transaction moves the database from one valid state to another | constraints, foreign keys, triggers |
| **Isolation** | Concurrent transactions do not see each other's partial work | MVCC snapshots and isolation levels |
| **Durability** | A committed transaction survives a crash | write-ahead log (WAL) flushed to disk at commit |

### Categories of SQL statements

| Category | Statements | Purpose |
|----------|------------|---------|
| DDL (Data Definition) | `CREATE`, `ALTER`, `DROP`, `TRUNCATE` | define the structure |
| DML (Data Manipulation) | `INSERT`, `UPDATE`, `DELETE`, `MERGE` | change the data |
| DQL (Data Query) | `SELECT` | read the data |
| DCL (Data Control) | `GRANT`, `REVOKE` | manage permissions |
| TCL (Transaction Control) | `BEGIN`, `COMMIT`, `ROLLBACK`, `SAVEPOINT` | group statements into transactions |

In PostgreSQL, DDL is **transactional**: `CREATE TABLE` inside a transaction that is rolled back leaves no trace. `schema.sql` wraps everything in `BEGIN ... COMMIT` for this reason. Many other databases commit DDL implicitly.

### Logical order of a SELECT

A `SELECT` is written in one order but evaluated in another. This explains why a column alias defined in `SELECT` cannot be used in `WHERE`:

```
FROM / JOIN  →  WHERE  →  GROUP BY  →  HAVING  →  SELECT (incl. window functions)
→  DISTINCT  →  ORDER BY  →  LIMIT / OFFSET
```

---

## 3. PostgreSQL Architecture

### Processes

```
 client ──TCP──▶ postmaster (listens on 5432)
                    │ fork() per connection
                    ▼
               backend process ──┐
               backend process ──┼──▶ shared memory (shared_buffers, WAL buffers, lock table)
               backend process ──┘                │
                                                  ▼
 background processes: checkpointer, background writer, WAL writer,
 autovacuum launcher/workers, stats, logical replication workers
```

- The **postmaster** accepts connections and **forks one backend process per connection**. Each backend has its own private memory (`work_mem` for sorts and hashes, catalog caches). This is why connections are expensive in PostgreSQL and why [connection pooling](#17-connection-pooling) matters. `max_connections` defaults to 100.
- **shared_buffers** is PostgreSQL's page cache shared by all backends. The operating system page cache sits underneath it.
- The **WAL writer**, **checkpointer** and **background writer** move changes from memory to disk ([section 13](#13-mvcc-vacuum-and-wal)).
- **Autovacuum** cleans up dead row versions left behind by updates and deletes.

### Storage layout

- Each table (the **heap**) and each index is stored as files of **8 kB pages** under the data directory.
- A heap page holds a header, an array of item pointers and the tuples (rows). A row's physical address is its **ctid**: `(page number, item number)`.
- Indexes are separate structures whose entries point to heap ctids.
- Large values are compressed or moved to a separate **TOAST** table ([section 18](#18-cursors-and-large-values-toast)).

Hierarchy of objects:

```
cluster (one server instance)
└── database (task_tracker)
    └── schema (public)
        └── tables, indexes, views, sequences, types, functions
```

### Notable features in PostgreSQL 18

- `uuidv7()`: generates time-ordered UUIDs; used by `schema.sql`.
- **B-tree skip scan**: a multicolumn index can be used even when the query has no condition on the leading column, if that column has few distinct values.
- **Asynchronous I/O** subsystem for faster sequential scans, bitmap heap scans and vacuum.

---

## 4. Data Modeling and Normalization

**Normalization** organizes tables so that each fact is stored exactly once. This prevents **anomalies**:

| Anomaly | Example with a denormalized `tasks` table that also stores `project_name` |
|---------|---------------------------------------------------------------------------|
| Update | Renaming a project requires updating every task row; missing one leaves inconsistent names |
| Insert | A project cannot be recorded until it has at least one task |
| Delete | Deleting the last task of a project loses the project's name |

### Normal forms

| Form | Rule | Violation example | Fix |
|------|------|-------------------|-----|
| **1NF** | Every column holds a single atomic value; no repeating groups | `tasks.labels = 'bug, backend'` | separate `labels` + `task_labels` tables |
| **2NF** | 1NF, and every non-key column depends on the **whole** composite key | `task_labels(task_id, label_id, task_title)`: `task_title` depends only on `task_id` | keep `title` in `tasks` only |
| **3NF** | 2NF, and non-key columns depend **only** on the key, not on other non-key columns | `tasks(project_id, project_name)`: `project_name` depends on `project_id` | `project_name` lives in `projects` |
| **BCNF** | Every determinant is a candidate key (a stricter 3NF) | rare in practice | split the table |

A common summary of 3NF: every non-key column depends on "the key, the whole key, and nothing but the key".

### Relationships

| Type | Implementation | In the task tracker |
|------|----------------|---------------------|
| One-to-many | foreign key on the "many" side | `projects` → `tasks` via `tasks.project_id` |
| Many-to-many | junction table with two foreign keys | `users` ↔ `projects` via `project_members`; `tasks` ↔ `labels` via `task_labels` |
| One-to-one | foreign key with a `UNIQUE` constraint | not used |
| Self-referencing | foreign key to the same table | `tasks.parent_task_id` → `tasks.id` (subtasks) |

### Denormalization

Normalization optimizes for correctness and write simplicity. Read-heavy systems sometimes **denormalize** on purpose (for example, a cached `comment_count` on `tasks`) to avoid joins or aggregations. The cost is keeping copies in sync, through triggers or application code. Normalize first, then denormalize only with a measured reason.

---

## 5. Keys and Constraints

Constraints are rules enforced by the database for every write, regardless of which application performs it.

| Constraint | Purpose | Example from `schema.sql` |
|------------|---------|---------------------------|
| `PRIMARY KEY` | Unique, non-null row identifier; creates a unique B-tree index | `id uuid PRIMARY KEY DEFAULT uuidv7()` |
| `FOREIGN KEY` | Value must exist in the referenced table | `project_id uuid NOT NULL REFERENCES projects (id)` |
| `NOT NULL` | Column must have a value | `title text NOT NULL` |
| `UNIQUE` | No duplicate values (NULLs are distinct by default) | `UNIQUE (project_id, name)` on `labels` |
| `CHECK` | Boolean expression must not be false | `CHECK (code ~ '^[A-Z][A-Z0-9]{1,9}$')` |
| `DEFAULT` | Value used when none is given | `status task_status NOT NULL DEFAULT 'todo'` |
| `EXCLUDE` | No two rows may satisfy an operator together (e.g. overlapping ranges) | not used; see below |

### Primary keys

- **Natural key:** a real-world attribute such as an email address. It can change, which then cascades into every foreign key.
- **Surrogate key:** a generated value with no business meaning (`uuid` or `bigint` identity). Preferred for most tables. Uniqueness of natural attributes is still enforced with a separate unique index, as done for `users.email`.
- **Composite key:** several columns together. Used for junction tables, e.g. `PRIMARY KEY (project_id, user_id)` in `project_members`.

### Foreign keys and referential actions

```sql
assignee_id uuid REFERENCES users (id) ON DELETE SET NULL
```

| Action | When the referenced row is deleted (or its key updated) |
|--------|----------------------------------------------------------|
| `NO ACTION` (default) | error, checked at the end of the statement (can be deferred) |
| `RESTRICT` | error, checked immediately |
| `CASCADE` | delete (or update) the referencing rows too |
| `SET NULL` | set the referencing column to NULL |
| `SET DEFAULT` | set the referencing column to its default |

Choices in the schema:

- `tasks.project_id`: `CASCADE`, because a task cannot exist without its project.
- `tasks.reporter_id`: `RESTRICT`, because a user who reported tasks must not be hard-deleted silently.
- `tasks.assignee_id`: `SET NULL`, because the task survives and becomes unassigned.

> **PostgreSQL does not create indexes on foreign key columns automatically**; only the referenced side (the primary key) is indexed. Without an index on `tasks.project_id`, deleting a project scans the whole `tasks` table to find the referencing rows, and joins on that column are slower. `schema.sql` indexes every foreign key column.

### Deferrable constraints

```sql
CONSTRAINT fk_x FOREIGN KEY (...) REFERENCES ... DEFERRABLE INITIALLY DEFERRED
```

A deferred constraint is checked at `COMMIT` instead of after each statement. This allows temporarily inconsistent states inside a transaction, such as inserting two rows that reference each other.

### Exclusion constraints

An exclusion constraint generalizes `UNIQUE` to other operators. For example, a room cannot be booked twice for overlapping times:

```sql
CREATE EXTENSION btree_gist;

CREATE TABLE bookings (
    room_id int,
    during  tstzrange,
    EXCLUDE USING gist (room_id WITH =, during WITH &&)
);
```

---

## 6. UUID vs Integer IDs

| Aspect | `bigint GENERATED ALWAYS AS IDENTITY` | `uuid` (v4, random) | `uuid` (v7, time-ordered) |
|--------|----------------------------------------|---------------------|---------------------------|
| Size | 8 bytes | 16 bytes | 16 bytes |
| Generated by | database sequence | anywhere (DB, app, client) | anywhere |
| Unique across tables, databases, shards | no | yes | yes |
| Guessable / enumerable in URLs | yes (`/tasks/1001` → try `/tasks/1002`) | no | no (but reveals creation time) |
| B-tree insert pattern | always at the right edge | random positions across the whole index | near the right edge |
| Index size and cache behaviour | best | worst: random page splits, poor cache hit rate, more WAL | close to integers |
| Human readability | easy | hard | hard |

**Why random UUIDs hurt indexes:** a B-tree keeps keys sorted. Sequential keys always land on the last leaf page, which stays in memory. Random keys land on any leaf page, so the working set becomes the whole index, pages split half-empty, and each first modification of a page after a checkpoint writes a full page image to the WAL.

**UUIDv7** places a 48-bit Unix millisecond timestamp in the most significant bits, followed by random bits. New values sort after older ones, so inserts behave almost like a sequence while keeping UUID benefits. PostgreSQL 18 generates them with `uuidv7()`; earlier versions offer only `gen_random_uuid()` (v4).

**Choice for the task tracker:** UUIDv7. IDs appear in API URLs, so they should not be guessable, and they can be generated by clients or other services without a database round-trip. The extra 8 bytes per key is acceptable at this scale.

Identity columns (rather than the older `serial`) are the standard way to define integer keys:

```sql
id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY
```

---

## 7. Data Types and Timestamps

### Choosing types

| Need | Type | Notes |
|------|------|-------|
| Whole numbers | `integer` (4 B), `bigint` (8 B) | prefer `bigint` for counters and IDs that may grow |
| Money and exact decimals | `numeric(12,2)` | never `real` or `double precision`, which are binary floating point |
| Text | `text` | `varchar(n)` has no performance advantage in PostgreSQL; enforce lengths with `CHECK` if needed |
| Yes/no | `boolean` | |
| Date only | `date` | e.g. `tasks.due_date` |
| Point in time | `timestamptz` | see below |
| Duration | `interval` | `now() - created_at` |
| Identifiers | `uuid` | 16 bytes, not 36 bytes of text |
| Semi-structured data | `jsonb` | binary, indexable with GIN; prefer it over `json` |
| Fixed set of values | `ENUM`, lookup table, or `CHECK` | see below |

### Enum vs lookup table vs CHECK

| Option | Pros | Cons |
|--------|------|------|
| `CREATE TYPE ... AS ENUM` | 4 bytes per value, type-safe, sorts in declaration order | adding values is easy (`ALTER TYPE ... ADD VALUE`), removing or renaming requires care |
| Lookup table + FK | values editable at runtime, can carry extra columns | needs a join to show names |
| `text` + `CHECK (status IN (...))` | simple | changing the list means altering the constraint |

The schema uses enums for `task_status`, `task_priority` and `project_role`, because these sets are small and change rarely.

### Timestamps

| Type | Stores | Use |
|------|--------|-----|
| `timestamptz` (timestamp with time zone) | an absolute instant, stored as UTC; shown in the session's `TimeZone` | **events**: created, updated, deleted, completed |
| `timestamp` (without time zone) | a wall-clock reading with no zone | rarely; e.g. "store opens at 09:00 local time" |

Despite the name, `timestamptz` does not store a time zone. It converts input to UTC and converts output back to the session's time zone. Using `timestamp` for events causes bugs as soon as servers or users are in different zones.

| Function | Returns |
|----------|---------|
| `now()` / `current_timestamp` | start time of the **current transaction** (the same value for every statement in it) |
| `statement_timestamp()` | start time of the current statement |
| `clock_timestamp()` | actual current time; changes during a statement |

Audit columns used in every mutable table of the schema:

```sql
created_at timestamptz NOT NULL DEFAULT now(),
updated_at timestamptz NOT NULL DEFAULT now(),
deleted_at timestamptz
```

`DEFAULT now()` only fills `updated_at` on insert. A `BEFORE UPDATE` trigger keeps it current on every update:

```sql
CREATE FUNCTION set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER tasks_set_updated_at
    BEFORE UPDATE ON tasks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

---

## 8. Soft Delete

A **soft delete** marks a row as deleted instead of removing it:

```sql
UPDATE tasks SET deleted_at = now() WHERE id = $1;   -- delete
UPDATE tasks SET deleted_at = NULL  WHERE id = $1;   -- restore
SELECT * FROM tasks WHERE deleted_at IS NULL;        -- read active rows
```

`deleted_at timestamptz` is preferred over `is_deleted boolean` because it also records **when** the row was deleted.

| Advantages | Disadvantages |
|------------|---------------|
| Accidental deletes can be undone | Every query must remember `deleted_at IS NULL` |
| History is kept for audits and analytics | `UNIQUE` constraints also count deleted rows |
| References from other rows stay valid | Foreign keys still point to "deleted" rows; `ON DELETE CASCADE` does not fire |
| | Tables and indexes keep growing |
| | Privacy laws (e.g. GDPR erasure requests) may still require a real delete |

Techniques used to reduce the disadvantages:

- **Partial unique indexes** enforce uniqueness only among active rows. A deleted user's email can be registered again:

  ```sql
  CREATE UNIQUE INDEX users_email_active_uq ON users (lower(email)) WHERE deleted_at IS NULL;
  ```

- **Partial indexes** for hot queries, so deleted rows do not take up index space:

  ```sql
  CREATE INDEX tasks_open_due_date_idx ON tasks (due_date)
      WHERE deleted_at IS NULL AND status NOT IN ('done', 'cancelled');
  ```

- **A view** that hides deleted rows, so queries cannot forget the filter:

  ```sql
  CREATE VIEW active_tasks AS SELECT * FROM tasks WHERE deleted_at IS NULL;
  ```

- **Archiving or purging**: a scheduled job hard-deletes or moves rows that have been soft-deleted for longer than a retention period.

---

## 9. Joins

| Join | Returns |
|------|---------|
| `INNER JOIN` | rows with a match on both sides |
| `LEFT JOIN` | all rows from the left table; NULLs where the right side has no match |
| `RIGHT JOIN` | all rows from the right table (a mirrored `LEFT JOIN`) |
| `FULL JOIN` | all rows from both sides, matched where possible |
| `CROSS JOIN` | every combination (Cartesian product) |
| Self join | a table joined to itself, e.g. tasks and their parent tasks |
| Semi join (`EXISTS`, `IN`) | left rows that have at least one match; no duplicates |
| Anti join (`NOT EXISTS`) | left rows that have no match |
| `LATERAL` | the right side may reference columns of the left side, like a per-row subquery |

```sql
-- every task with its assignee; unassigned tasks are kept (LEFT JOIN)
SELECT t.title, u.full_name
FROM tasks t
LEFT JOIN users u ON u.id = t.assignee_id;

-- the three most recent comments of each task (LATERAL)
SELECT t.title, c.body, c.created_at
FROM tasks t
CROSS JOIN LATERAL (
    SELECT body, created_at
    FROM comments
    WHERE task_id = t.id AND deleted_at IS NULL
    ORDER BY created_at DESC
    LIMIT 3
) c;
```

Pitfalls:

- A condition on the right table of a `LEFT JOIN` placed in `WHERE` turns it into an inner join, because NULL rows fail the condition. Put such conditions in the `ON` clause instead.
- `NOT IN (subquery)` returns no rows if the subquery yields any NULL. `NOT EXISTS` does not have this problem.
- Joining two one-to-many relationships at once (tasks → comments and tasks → labels) multiplies rows. Aggregate each relationship separately or use subqueries.

How PostgreSQL **executes** joins (nested loop, hash join, merge join) is covered in [section 14](#14-algorithms-used-in-databases).

---

## 10. Indexing

An index is a separate data structure that maps column values to row locations, so that a query can find matching rows without reading the whole table. Indexes trade **extra storage and slower writes** for **faster reads**.

### 10.1 How a B-tree index works

The default index type is a **B-tree** (strictly a B+tree: all keys are in the leaves, and the leaves are linked). PostgreSQL's implementation is based on the Lehman–Yao algorithm, which adds a right-link to each page so that readers and writers can work concurrently with minimal locking.

```
                         ┌───────────────┐
                         │   M     T     │                 root page
                         └──┬─────┬────┬─┘
             ┌──────────────┘     │    └──────────────┐
     ┌───────▼───────┐    ┌───────▼───────┐    ┌──────▼────────┐
     │   D     H     │    │   P     R     │    │   W     Y     │   internal pages
     └─┬─────┬─────┬─┘    └───────────────┘    └───────────────┘
       ▼     ▼     ▼
   ┌──────┐┌──────┐┌──────┐
   │A B C │⇄│D E G │⇄│H J K │ ⇄ ...                       leaf pages (doubly linked)
   └──────┘└──────┘└──────┘
   each leaf entry = (key, ctid) → the row's location in the heap
```

- Every page is 8 kB and holds hundreds of keys, so the tree is very shallow. Even with hundreds of millions of rows, a lookup reads only 3–4 index pages.
- Keys are kept **sorted**, so the same index serves equality (`=`), ranges (`<`, `BETWEEN`), `ORDER BY`, `MIN`/`MAX` and prefix matches (`LIKE 'abc%'` with the `C` collation or `text_pattern_ops`).
- An index lookup has three steps (Use The Index, Luke):
  1. **tree traversal**, from the root to the first matching leaf;
  2. **following the leaf chain** for every further match;
  3. **fetching each matching row from the table** (heap).

  Step 1 is cheap. Steps 2 and 3 grow with the number of matching rows. An index is therefore most valuable when it is **selective**, meaning it matches a small fraction of the table.
- Inserting into a full leaf **splits** the page in two and adds a new key to the parent.
- Since PostgreSQL 13, B-trees **deduplicate** repeated keys, which makes indexes on low-cardinality columns much smaller.

### 10.2 Scan types

| Scan | What happens | Chosen when |
|------|--------------|-------------|
| **Seq Scan** | reads every page of the table | many rows match, or the table is small |
| **Index Scan** | walks the index, fetches each matching row from the heap | few rows match |
| **Index Only Scan** | answers from the index alone, without visiting the heap | all needed columns are in the index and the pages are marked all-visible in the visibility map |
| **Bitmap Index Scan + Bitmap Heap Scan** | collects matching row locations into a bitmap, then reads heap pages in physical order; can combine several indexes with `BitmapAnd` / `BitmapOr` | a medium number of rows match |

A sequential scan is not always bad. Reading a table sequentially is much faster per page than random index lookups, so for queries that touch a large share of the table, a Seq Scan is the right choice.

### 10.3 Kinds of B-tree indexes

```sql
-- single column
CREATE INDEX tasks_reporter_id_idx ON tasks (reporter_id);

-- composite (multicolumn): column order matters
CREATE INDEX tasks_project_id_status_idx ON tasks (project_id, status);

-- unique
CREATE UNIQUE INDEX projects_code_active_uq ON projects (code) WHERE deleted_at IS NULL;

-- partial: indexes only the rows that match the WHERE clause
CREATE INDEX tasks_open_due_date_idx ON tasks (due_date)
    WHERE deleted_at IS NULL AND status NOT IN ('done', 'cancelled');

-- expression: indexes the result of an expression
CREATE UNIQUE INDEX users_email_active_uq ON users (lower(email)) WHERE deleted_at IS NULL;

-- covering: INCLUDE stores extra columns in the leaves to enable index-only scans
CREATE INDEX comments_task_id_created_at_cover_idx
    ON comments (task_id, created_at) INCLUDE (author_id);

-- built without blocking writes (cannot run inside a transaction block)
CREATE INDEX CONCURRENTLY tasks_due_date_idx ON tasks (due_date);
```

**Composite index column order.** An index on `(project_id, status)` is sorted by `project_id` first, then by `status` within each project, like a phone book sorted by last name and then first name.

| Query condition | Can it use `(project_id, status)` efficiently? |
|-----------------|-----------------------------------------------|
| `project_id = ?` | yes (leftmost prefix) |
| `project_id = ? AND status = ?` | yes |
| `project_id = ? ORDER BY status` | yes, no sort needed |
| `status = ?` only | normally no; PostgreSQL 18 can use a **skip scan** when `project_id` has few distinct values |

Rule of thumb: put columns compared with **equality first** and the column used for **ranges or sorting last**.

### 10.4 When an index is not used

| Cause | Example | Fix |
|-------|---------|-----|
| A function is applied to the column | `WHERE lower(email) = ?` with an index on `email` | expression index on `lower(email)` |
| Leading wildcard | `WHERE title LIKE '%api%'` | trigram GIN index (`pg_trgm`) or full-text search |
| Low selectivity | `WHERE status = 'todo'` when 90% of tasks are `todo` | none needed; a Seq Scan is cheaper |
| A cast is applied to the column | `WHERE created_at::date = '2026-12-01'` | compare a range instead: `created_at >= '2026-12-01' AND created_at < '2026-12-02'` |
| Statistics are stale | after a bulk load | run `ANALYZE` |
| Small table | a few hundred rows | none needed |

### 10.5 Other index types

| Type | Structure | Good for |
|------|-----------|----------|
| **B-tree** | balanced sorted tree | equality, ranges, sorting; the default |
| **Hash** | hash table | equality only; rarely better than B-tree |
| **GIN** (Generalized Inverted Index) | maps each element to the rows that contain it | `jsonb`, arrays, full-text search, trigram search |
| **GiST** (Generalized Search Tree) | balanced tree of bounding predicates | geometry, ranges, nearest-neighbour, exclusion constraints |
| **SP-GiST** | space-partitioned tree (quadtree, radix trie) | IP addresses, phone numbers, points |
| **BRIN** (Block Range Index) | min/max summary per range of pages | very large tables whose values follow physical order, e.g. append-only logs by timestamp; tiny in size |

```sql
CREATE INDEX events_payload_gin ON events USING gin (payload jsonb_path_ops);
CREATE INDEX logs_created_brin  ON logs   USING brin (created_at);
```

### 10.6 The cost of indexes

- Every `INSERT`, and every `UPDATE` that changes an indexed column, must update each affected index.
- Indexes use disk and memory, and they compete with table data for the cache.
- **HOT updates** (Heap-Only Tuples): when an update changes no indexed column and the new row version fits on the same page, PostgreSQL skips index maintenance entirely. Avoid indexing frequently updated columns unless queries need them.
- Find unused indexes with `pg_stat_user_indexes.idx_scan` and drop them.

### 10.7 PostgreSQL vs MySQL (InnoDB) indexing

| | PostgreSQL | MySQL InnoDB |
|-|------------|--------------|
| Table storage | **heap**: rows in no particular order | **clustered index**: rows stored inside the primary key B-tree, sorted by primary key |
| Secondary index entries point to | the row's physical location (ctid) | the row's **primary key** value |
| Secondary index lookup | index → heap (one extra page read) | secondary index → primary key index → row (two tree traversals) |
| Update that moves a row | new row version gets a new ctid, so every index needs a new entry (unless the update is HOT) | secondary indexes do not change unless their own columns change |
| Effect of a random primary key | affects only the PK index | affects the table itself, because rows are stored in key order |

---

## 11. Query Planning and EXPLAIN

PostgreSQL has a **cost-based optimizer**. For each query it considers alternative plans (scan types, join orders, join algorithms), estimates each plan's cost from table **statistics**, and runs the cheapest one.

- Statistics are collected by `ANALYZE`, which autovacuum runs automatically. They include the most common values per column, histograms, the number of distinct values and the correlation between physical and logical order. They are visible in the `pg_stats` view.
- Wrong estimates are the most common cause of bad plans. After bulk loads, run `ANALYZE table_name`.

```sql
EXPLAIN                     SELECT ...;   -- the estimated plan only
EXPLAIN (ANALYZE, BUFFERS)  SELECT ...;   -- runs the query; actual times, row counts and pages read
```

Reading a plan (illustrative output):

```
Index Scan using tasks_project_id_status_idx on tasks  (cost=0.29..8.31 rows=1 width=120)
                                                       (actual time=0.020..0.022 rows=1 loops=1)
  Index Cond: ((project_id = '...'::uuid) AND (status = 'todo'::task_status))
  Buffers: shared hit=3
```

| Field | Meaning |
|-------|---------|
| `cost=0.29..8.31` | estimated startup cost .. total cost, in arbitrary units |
| `rows=1` (first line) | estimated rows |
| `actual time`, `rows`, `loops` | measured values (only with `ANALYZE`) |
| `Buffers: shared hit=3` | pages found in shared buffers; `read=` means pages read from disk |

- Plans are trees, read from the innermost (most indented) node outwards.
- A large gap between estimated and actual `rows` points to stale or insufficient statistics.
- `EXPLAIN ANALYZE` really executes the statement. Wrap `INSERT`, `UPDATE` and `DELETE` in `BEGIN; ... ROLLBACK;` when analyzing them.
- On a table with only a few rows, PostgreSQL usually chooses a Seq Scan even when an index exists, because reading one page is cheaper than reading index pages plus a heap page. For experiments only, `SET enable_seqscan = off;` forces index use.

---

## 12. Transactions and Concurrency

### 12.1 Transaction basics

```sql
BEGIN;
UPDATE tasks SET status = 'done', completed_at = now() WHERE id = $1;
INSERT INTO comments (task_id, author_id, body) VALUES ($1, $2, 'Closing this task.');
COMMIT;      -- or ROLLBACK; to discard both changes
```

- Every statement runs in a transaction. Without `BEGIN`, each statement is its own transaction (**autocommit**, DBeaver's default mode).
- If a statement fails inside a transaction block, the whole transaction is aborted. Every later statement fails with *"current transaction is aborted, commands ignored until end of transaction block"* until `ROLLBACK`.
- **Savepoints** allow partial rollback:

  ```sql
  BEGIN;
  INSERT INTO labels (project_id, name) VALUES ($1, 'backend');
  SAVEPOINT before_risky;
  INSERT INTO labels (project_id, name) VALUES ($1, 'backend');  -- unique violation
  ROLLBACK TO SAVEPOINT before_risky;                            -- the first insert survives
  COMMIT;
  ```

- Keep transactions **short**. A long-running transaction holds locks and prevents VACUUM from removing dead rows across the whole database.

### 12.2 Isolation levels

Read phenomena:

| Phenomenon | Description |
|------------|-------------|
| Dirty read | reading another transaction's uncommitted changes |
| Non-repeatable read | reading the same row twice gives different values because another transaction committed in between |
| Phantom read | re-running a query returns a different **set** of rows |
| Lost update | two transactions read, modify and write the same value; one write overwrites the other |
| Serialization anomaly | the result of concurrent transactions matches no serial (one-at-a-time) order |

Isolation levels in PostgreSQL (from the official documentation):

| Level | Dirty read | Non-repeatable read | Phantom read | Serialization anomaly |
|-------|------------|---------------------|--------------|-----------------------|
| Read Uncommitted | allowed by the standard, **not in PostgreSQL** | possible | possible | possible |
| **Read Committed** (default) | not possible | possible | possible | possible |
| Repeatable Read | not possible | not possible | allowed by the standard, **not in PostgreSQL** | possible |
| Serializable | not possible | not possible | not possible | not possible |

- **Read Committed:** each **statement** sees a snapshot taken when that statement starts.
- **Repeatable Read:** the whole **transaction** sees one snapshot taken at its first statement (snapshot isolation). If it tries to update a row that another transaction changed after the snapshot, it fails with *"could not serialize access due to concurrent update"*.
- **Serializable:** implemented with **Serializable Snapshot Isolation (SSI)**. It tracks read/write dependencies and aborts one transaction if a cycle could produce a non-serial result. The application must be ready to **retry** transactions that fail with SQLSTATE `40001`.

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
...
COMMIT;
```

### 12.3 Preventing lost updates

```sql
-- Unsafe at Read Committed: read in the application, then write back
SELECT priority FROM tasks WHERE id = $1;            -- app computes the new value
UPDATE tasks SET priority = $2 WHERE id = $1;        -- may overwrite a concurrent change

-- Safe: compute the new value inside the UPDATE (atomic read-modify-write)
UPDATE accounts SET balance = balance - 100 WHERE id = $1;

-- Safe: lock the row first (pessimistic locking)
BEGIN;
SELECT * FROM tasks WHERE id = $1 FOR UPDATE;        -- other writers wait
UPDATE tasks SET priority = 'urgent' WHERE id = $1;
COMMIT;

-- Safe: optimistic locking with a version check
UPDATE tasks SET priority = 'urgent'
WHERE id = $1 AND updated_at = $2;                   -- 0 rows updated → someone changed it
```

### 12.4 Locks

- Readers never block writers, and writers never block readers (thanks to MVCC). Two writers on the **same row** do block each other.
- Row-level locks: `FOR UPDATE`, `FOR NO KEY UPDATE`, `FOR SHARE`, `FOR KEY SHARE`.
- `NOWAIT` raises an error instead of waiting. `SKIP LOCKED` skips locked rows, which turns a table into a safe **job queue** for several workers.
- DDL such as `ALTER TABLE` takes strong table locks. On busy tables, set `lock_timeout` before running DDL so that it does not queue behind long transactions and block everything else.
- **Deadlock:** transaction A waits for B while B waits for A. PostgreSQL checks for cycles after `deadlock_timeout` (1 s by default) and aborts one of the transactions. Avoid deadlocks by locking rows in a consistent order.
- **Advisory locks** (`pg_advisory_lock(key)`) are application-defined locks, useful to ensure that only one instance runs a scheduled job.

---

## 13. MVCC, VACUUM and WAL

### 13.1 MVCC (Multi-Version Concurrency Control)

PostgreSQL never overwrites a row in place. Instead:

- `INSERT` creates a row version with `xmin` = the inserting transaction ID.
- `UPDATE` marks the old version with `xmax` = the updating transaction ID and **inserts a new version**, which gets a new ctid.
- `DELETE` only sets `xmax`.
- Each transaction has a **snapshot** that defines which transaction IDs are visible to it. Every row version is checked against the snapshot, so readers see a consistent state without taking locks.

These hidden system columns can be queried:

```sql
SELECT ctid, xmin, xmax, title FROM tasks;
UPDATE tasks SET title = title WHERE ...;
SELECT ctid, xmin, xmax, title FROM tasks;   -- ctid and xmin have changed
```

### 13.2 VACUUM

Old row versions that no snapshot can see any more are **dead tuples**. They take space until VACUUM removes them.

| Command | Effect |
|---------|--------|
| `VACUUM` | marks dead tuples' space as reusable and updates the visibility map; does not block reads or writes |
| `VACUUM (ANALYZE)` | also refreshes planner statistics |
| `VACUUM FULL` | rewrites the table to return space to the OS; takes an exclusive lock |
| autovacuum | runs VACUUM and ANALYZE automatically based on the number of changed rows |

- **Bloat** happens when dead tuples accumulate faster than they are cleaned, for example because of a long-running transaction that keeps old snapshots alive.
- Transaction IDs are 32-bit and wrap around. VACUUM **freezes** old rows so that they stay visible forever. If freezing falls too far behind, PostgreSQL eventually refuses new transactions to protect the data. Monitor this with `age(datfrozenxid)` in `pg_database`.

### 13.3 WAL (Write-Ahead Log)

**Rule:** a change is written to the sequential **write-ahead log** and flushed to disk **before** the modified data pages are written.

1. A transaction changes pages in shared buffers and appends WAL records.
2. On `COMMIT`, the WAL up to the commit record is flushed (`fsync`). The commit is now durable.
3. Dirty data pages are written later by the background writer and the **checkpointer**.
4. After a crash, PostgreSQL replays WAL from the last checkpoint (**redo**) to rebuild any lost page changes. No undo phase is needed, because uncommitted row versions are simply invisible under MVCC.

Benefits: commits need only a sequential write instead of random page writes, and the same WAL stream powers **replication** and **point-in-time recovery**. Setting `synchronous_commit = off` makes commits faster at the risk of losing the last few transactions in a crash (without corruption).

---

## 14. Algorithms Used in Databases

| Area | Algorithm / data structure | Where it appears in PostgreSQL |
|------|----------------------------|--------------------------------|
| Indexing | B+tree (Lehman–Yao B-link tree) | default index type |
| | Hash table | hash indexes, hash joins, hash aggregation |
| | Inverted index | GIN |
| | R-tree-like balanced trees | GiST |
| | Quadtree, radix trie | SP-GiST |
| | Block range min/max summaries | BRIN |
| | Bloom filter | `bloom` extension; BRIN bloom operator class |
| Joins | Nested loop, hash join, merge join | see below |
| Sorting | In-memory quicksort, top-N heapsort, external merge sort, incremental sort | `Sort` node; method shown by `EXPLAIN ANALYZE` |
| Aggregation | Hash aggregate vs sorted (group) aggregate | `HashAggregate`, `GroupAggregate` |
| Query optimization | Cost-based search with dynamic programming over join orders | the planner |
| | Genetic algorithm (GEQO) | used instead when a query joins 12 or more relations (`geqo_threshold`) |
| Concurrency control | MVCC with snapshots | all isolation levels |
| | Serializable Snapshot Isolation with predicate locks | `SERIALIZABLE` level |
| | Wait-for graph cycle detection | deadlock detector |
| Durability | Write-ahead logging, checkpoints, group commit | WAL |
| Caching | Clock-sweep (approximation of LRU) | page replacement in shared buffers |
| Storage | Slotted pages; pglz / LZ4 compression | heap pages; TOAST |
| Distribution | Consistent hashing, two-phase commit, Raft/Paxos consensus | sharding solutions; `PREPARE TRANSACTION`; HA tools such as Patroni use consensus stores (etcd) |

### Join algorithms

| Algorithm | How it works | Cost | Best for |
|-----------|--------------|------|----------|
| **Nested Loop** | for each outer row, look up matching inner rows (ideally through an index) | O(N × M); O(N × log M) with an index | small outer input with an indexed inner side; the only option for non-equality joins |
| **Hash Join** | build a hash table on the smaller input, then probe it with each row of the other | O(N + M) | large unsorted inputs joined on equality; spills to disk in batches if the hash table exceeds `work_mem` |
| **Merge Join** | sort both inputs on the join key (or read them in order from an index), then walk both lists together | O(N log N + M log M), or O(N + M) if already sorted | large inputs that are already sorted |

### Sorting

| Method in `EXPLAIN` | Meaning |
|---------------------|---------|
| `quicksort` | all rows fit in `work_mem` |
| `top-N heapsort` | `ORDER BY ... LIMIT n`: only the best n rows are kept in a heap |
| `external merge` | rows did not fit in `work_mem`; sorted runs are written to temporary files and merged |

An index already in the required order avoids sorting completely.

### B-tree vs LSM-tree

PostgreSQL, MySQL and most relational databases use **B-trees**, which update pages in place and are optimized for reads. Write-heavy stores such as RocksDB, Cassandra and ScyllaDB use **LSM-trees** (Log-Structured Merge trees): writes go to an in-memory table that is flushed to sorted immutable files, which are merged (compacted) in the background. LSM-trees offer higher write throughput at the cost of more work on reads and background compaction.

---

## 15. Partitioning

**Partitioning** splits one large logical table into smaller physical tables (**partitions**) inside the **same** database server. Queries still use the parent table name.

| Kind | Split by | Example |
|------|----------|---------|
| **Horizontal** (what PostgreSQL's declarative partitioning does) | rows | events from December in one partition, January in another |
| **Vertical** | columns | rarely used large columns moved to a separate table with the same key |

### Declarative partitioning

| Method | Rows are assigned by | Typical use |
|--------|----------------------|-------------|
| `RANGE` | value ranges | time series, logs, events |
| `LIST` | explicit values | region, tenant tier, country |
| `HASH` | hash of the key modulo N | spreading load evenly when no natural range exists |

Example: an activity log for the task tracker, partitioned by month:

```sql
CREATE TABLE task_events (
    id          uuid        NOT NULL DEFAULT uuidv7(),
    task_id     uuid        NOT NULL,
    event_type  text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id, created_at)          -- must include the partition key
) PARTITION BY RANGE (created_at);

CREATE TABLE task_events_2026_12 PARTITION OF task_events
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');      -- upper bound is exclusive
CREATE TABLE task_events_2027_01 PARTITION OF task_events
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE task_events_default PARTITION OF task_events DEFAULT;

CREATE INDEX ON task_events (task_id);   -- created on every partition automatically
```

```sql
-- LIST and HASH variants
CREATE TABLE customers (id uuid, region text, ...) PARTITION BY LIST (region);
CREATE TABLE customers_asia PARTITION OF customers FOR VALUES IN ('BD', 'IN', 'JP');

CREATE TABLE sessions (user_id uuid, ...) PARTITION BY HASH (user_id);
CREATE TABLE sessions_p0 PARTITION OF sessions FOR VALUES WITH (MODULUS 4, REMAINDER 0);
```

Benefits:

- **Partition pruning:** a query with `WHERE created_at >= '2027-01-01'` only scans the matching partitions (visible in `EXPLAIN`).
- **Fast data removal:** dropping an old month is `ALTER TABLE ... DETACH PARTITION` followed by `DROP TABLE`, which is instant and creates no dead tuples, unlike a large `DELETE`.
- Smaller indexes per partition, and VACUUM works on one partition at a time.

Limitations:

- Primary keys and unique constraints must include the partition key.
- Queries that do not filter on the partition key must scan every partition.
- Thousands of partitions increase planning time. Partitioning starts paying off for tables with many millions of rows, not for small tables like the task tracker's.

---

## 16. Replication and Sharding

### 16.1 Scaling options, in the order to try them

1. Optimize queries and indexes (`EXPLAIN ANALYZE`).
2. **Vertical scaling:** more CPU, RAM and faster disks.
3. **Connection pooling.**
4. **Caching** frequently read data (e.g. Redis).
5. **Read replicas** for read-heavy workloads.
6. **Partitioning** for very large tables.
7. **Sharding:** only when a single primary can no longer handle the writes or the data size.

### 16.2 Replication

| Type | How it works | Use |
|------|--------------|-----|
| **Streaming (physical) replication** | standbys continuously replay the primary's WAL; an exact byte-level copy | read replicas (hot standby), failover |
| **Logical replication** | publishes row changes per table (`CREATE PUBLICATION` / `CREATE SUBSCRIPTION`) | replicating selected tables, zero-downtime major-version upgrades |
| Synchronous vs asynchronous | the primary waits (or not) for a standby to confirm before acknowledging `COMMIT` | durability vs latency trade-off |

With asynchronous replicas, reads can be slightly stale (**replication lag**). A user who has just updated a task may not see the change if the next read goes to a replica.

### 16.3 Sharding

**Sharding** is horizontal partitioning **across multiple database servers**. Each server (**shard**) holds a subset of the rows, chosen by a **shard key**.

| | Partitioning | Sharding |
|-|--------------|----------|
| Location | one server | many servers |
| Routing | done by PostgreSQL | done by the application, a proxy or an extension |
| Transactions and joins across parts | normal | difficult (distributed) |
| Scales writes beyond one machine | no | yes |

**Strategies:**

| Strategy | Routing | Trade-off |
|----------|---------|-----------|
| Range | `user_id` A–M → shard 1, N–Z → shard 2 | simple, but can create hotspots |
| Hash | `hash(key) % N` | even distribution, but changing N moves almost all keys |
| **Consistent hashing** | servers and keys are placed on a hash ring; a key belongs to the next server clockwise | adding or removing a server moves only about 1/N of the keys |
| Directory (lookup) | a mapping table records which shard holds which key | flexible, but the directory is an extra dependency |

**Choosing a shard key:** high cardinality, even distribution, and present in most queries. For a multi-tenant task tracker, `project_id` (or a tenant/organization ID) keeps all of a project's tasks, comments and labels on one shard, so most queries touch a single shard.

**Costs of sharding:**

- Joins and transactions across shards are complex (two-phase commit) or impossible.
- Resharding and rebalancing are operationally hard.
- Schema migrations must run on every shard.
- Unique constraints and sequences are not global, which is another reason to use UUIDs.
- The application or a routing layer becomes more complex.

**PostgreSQL tools:** the **Citus** extension (distributed tables with automatic routing), `postgres_fdw` (query remote tables as if local), and application-level routing.

---

## 17. Connection Pooling

### Why pool

Because PostgreSQL **forks a process for every connection**:

- Opening a connection is slow: a TCP handshake, possibly TLS, authentication and a process fork.
- Each connection uses several MB of memory. Thousands of mostly idle connections waste RAM and slow down snapshot computation.
- `max_connections` is limited (100 by default). Web servers with many workers, or serverless functions, can exhaust it.

A **connection pool** keeps a set of open connections and lends them to requests. A request borrows a connection, runs its queries and returns it, so the connection setup cost is paid once instead of per request.

### Where pooling happens

| Level | Examples | Notes |
|-------|----------|-------|
| Application-side | `psycopg_pool` (Python), SQLAlchemy's pool, `pg.Pool` (Node.js), HikariCP (Java) | one pool per application process |
| External pooler | **PgBouncer**, Pgpool-II, cloud proxies | many applications or processes share one pool in front of PostgreSQL |

Application-side pool with psycopg 3:

```python
from psycopg_pool import ConnectionPool

DSN = "postgresql://postgres_admin:admin_password@localhost:5432/task_tracker"

with ConnectionPool(DSN, min_size=2, max_size=10) as pool:
    with pool.connection() as conn:          # borrow; returned automatically
        rows = conn.execute(
            "SELECT title FROM tasks WHERE deleted_at IS NULL"
        ).fetchall()
```

### PgBouncer pool modes

| Mode | A server connection is assigned for | Limitations |
|------|-------------------------------------|-------------|
| Session | the whole client session | least savings; everything works |
| **Transaction** | one transaction | most common; session state (`SET`, session advisory locks, `LISTEN`, temporary tables) does not carry over between transactions |
| Statement | one statement | multi-statement transactions are not allowed |

```ini
; pgbouncer.ini (example)
[databases]
task_tracker = host=127.0.0.1 port=5432 dbname=task_tracker

[pgbouncer]
listen_port = 6432
pool_mode = transaction
max_client_conn = 1000
default_pool_size = 20
```

### Pool sizing

More connections do not mean more throughput. A server can only run as many queries in parallel as it has CPU cores and disk capacity. Beyond that, extra connections add context switching and lock contention. A widely quoted starting point (from the HikariCP project) is:

```
connections = (CPU cores × 2) + effective number of disks
```

Measure and adjust from there. Also set a **timeout** for acquiring a connection, so that an exhausted pool fails fast instead of hanging requests indefinitely.

---

## 18. Cursors and Large Values (TOAST)

### Cursors

A **client-side** cursor (the default in most drivers) sends the entire result to the client before the first row is processed. For large results this can exhaust the application's memory. A **server-side cursor** keeps the result on the server and fetches it in batches:

```sql
BEGIN;
DECLARE task_cursor CURSOR FOR
    SELECT id, title FROM tasks ORDER BY created_at;
FETCH 100 FROM task_cursor;     -- rows 1–100
FETCH 100 FROM task_cursor;     -- rows 101–200
CLOSE task_cursor;
COMMIT;
```

In psycopg, passing a name creates a server-side cursor: `conn.cursor(name="tasks")`. Cursors live inside a transaction unless declared `WITH HOLD`.

For paging through results in an API, **keyset pagination** ([section 21](#21-example-queries)) is usually better than cursors, because it needs no open transaction between requests.

### TOAST (The Oversized-Attribute Storage Technique)

- A row must fit in an 8 kB page. When a row grows beyond about 2 kB, PostgreSQL first **compresses** large values (pglz by default, LZ4 optionally) and, if still too large, moves them **out of line** into a separate TOAST table in chunks. A single value can be up to 1 GB.
- This is transparent to queries, but fetching a TOASTed value means extra reads and decompression.
- Practical consequences:
  - Avoid `SELECT *` on tables with large `text` or `jsonb` columns when those columns are not needed.
  - Updating a row where a large value did not change does not rewrite that value.
  - Very large documents or files belong in object storage, with only the reference stored in the database.

---

## 19. Security

### Lessons from compromised PostgreSQL instances

Attackers continuously scan the internet for open port 5432. Instances exposed with default or weak passwords are taken over within hours. With superuser access, an attacker can run shell commands on the server through `COPY ... FROM PROGRAM` and, for example, install cryptocurrency miners.

Defences:

- **Never expose the database to the internet.** Publish the port only on localhost when using Docker:

  ```bash
  -p 127.0.0.1:5432:5432
  ```

  Ports published by Docker bypass `ufw` firewall rules on Linux, so a plain `-p 5432:5432` is reachable from the network if the host has a public address.
- Use strong, unique passwords. PostgreSQL's default password hashing is `scram-sha-256`.
- Restrict which hosts and users may connect in `pg_hba.conf`.
- Connect applications with a **least-privilege role**, never with the superuser:

  ```sql
  CREATE ROLE task_app LOGIN PASSWORD '<strong-password>';
  GRANT CONNECT ON DATABASE task_tracker TO task_app;
  GRANT USAGE ON SCHEMA public TO task_app;
  GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO task_app;
  ```

### TLS

- Enable TLS on the server with `ssl = on`, plus `ssl_cert_file` and `ssl_key_file`. The key file must be readable only by the postgres user.
- Clients choose a `sslmode`: `disable`, `allow`, `prefer` (the default in libpq), `require`, `verify-ca`, `verify-full`. Only `verify-full` checks both the certificate chain and the host name, which protects against man-in-the-middle attacks.

### SQL injection

Never build SQL by concatenating user input. Always pass values as **parameters**:

```python
# Unsafe
conn.execute(f"SELECT * FROM users WHERE email = '{email}'")

# Safe: the driver sends the value separately from the SQL text
conn.execute("SELECT * FROM users WHERE email = %s", (email,))
```

---

## 20. Task Tracker Schema

The complete DDL is in [`schema.sql`](schema.sql).

### Entity-relationship diagram

```mermaid
erDiagram
    users ||--o{ projects : owns
    users ||--o{ project_members : "member of"
    projects ||--o{ project_members : has
    projects ||--o{ tasks : contains
    projects ||--o{ labels : defines
    users ||--o{ tasks : reports
    users |o--o{ tasks : "assigned to"
    tasks |o--o{ tasks : "parent of"
    tasks ||--o{ comments : has
    users ||--o{ comments : writes
    tasks ||--o{ task_labels : tagged
    labels ||--o{ task_labels : "applied as"
```

### Tables

| Table | Key columns | Notes |
|-------|-------------|-------|
| `users` | `id`, `email`, `full_name` | email unique among active users, case-insensitive |
| `projects` | `id`, `code`, `name`, `owner_id` → users | `code` like `API`; unique among active projects |
| `project_members` | PK (`project_id`, `user_id`), `role` | many-to-many between users and projects |
| `tasks` | `id`, `project_id`, `parent_task_id`, `title`, `status`, `priority`, `reporter_id`, `assignee_id`, `due_date`, `completed_at` | subtasks through the self-reference |
| `comments` | `id`, `task_id`, `author_id`, `body` | ordered by `created_at` |
| `labels` | `id`, `project_id`, `name`, `color` | unique name per project; color as `#RRGGBB` |
| `task_labels` | PK (`task_id`, `label_id`) | many-to-many between tasks and labels |

### Design decisions

| Requirement | Implementation |
|-------------|----------------|
| Primary keys | `uuid DEFAULT uuidv7()` on entity tables; composite keys on junction tables |
| Foreign keys | every relationship, with an explicit `ON DELETE` action chosen per relationship |
| Constraints | `NOT NULL`; `CHECK` for formats, lengths and the rule "`completed_at` is set exactly when the status is `done`"; `UNIQUE` |
| Timestamps | `created_at`, `updated_at` (`timestamptz`); `updated_at` maintained by a trigger |
| Soft delete | `deleted_at timestamptz` on `users`, `projects`, `tasks`, `comments`; partial unique indexes |
| Indexes | every foreign key column; composite indexes for the main queries; one partial index for open tasks by due date |
| Normalization | 3NF: project data only in `projects`, labels in their own table, membership in a junction table |
| Fixed value sets | `task_status`, `task_priority`, `project_role` enums |

Known simplifications:

- A label can technically be attached to a task of a different project. Enforcing this would require composite foreign keys that include `project_id`.
- `tasks_not_own_parent` prevents a task from being its own parent, but not longer cycles (A → B → A). That would need a trigger.

---

## 21. Example Queries

These queries run against the schema in `schema.sql`. `$1`, `$2` mark parameters supplied by the application.

### 21.1 Sample data

```sql
INSERT INTO users (email, full_name) VALUES
    ('alice@example.com', 'Alice Rahman'),
    ('bob@example.com',   'Bob Karim'),
    ('carol@example.com', 'Carol Das')
RETURNING id, email;

INSERT INTO projects (code, name, owner_id)
SELECT 'API', 'Backend API', id
FROM users
WHERE email = 'alice@example.com';

INSERT INTO project_members (project_id, user_id, role)
SELECT p.id,
       u.id,
       CASE WHEN u.id = p.owner_id THEN 'owner'::project_role ELSE 'member'::project_role END
FROM projects p
CROSS JOIN users u
WHERE p.code = 'API';

INSERT INTO tasks (project_id, title, priority, reporter_id, assignee_id, due_date)
SELECT p.id, v.title, v.priority::task_priority, r.id, a.id, v.due_date
FROM (VALUES
        ('Design database schema', 'high',   'alice@example.com', 'bob@example.com',   DATE '2026-12-10'),
        ('Set up CI pipeline',     'medium', 'alice@example.com', 'carol@example.com', DATE '2026-12-01'),
        ('Write API docs',         'low',    'bob@example.com',   NULL,                NULL)
     ) AS v (title, priority, reporter_email, assignee_email, due_date)
JOIN projects p    ON p.code = 'API'
JOIN users r       ON r.email = v.reporter_email
LEFT JOIN users a  ON a.email = v.assignee_email;

-- a subtask
INSERT INTO tasks (project_id, parent_task_id, title, reporter_id)
SELECT project_id, id, 'Write migration for tasks table', reporter_id
FROM tasks
WHERE title = 'Design database schema';

INSERT INTO labels (project_id, name, color)
SELECT p.id, v.name, v.color
FROM projects p
CROSS JOIN (VALUES ('backend', '#1F77B4'), ('devops', '#2CA02C')) AS v (name, color)
WHERE p.code = 'API';

-- attach a label; running it twice does nothing (upsert)
INSERT INTO task_labels (task_id, label_id)
SELECT t.id, l.id
FROM tasks t
JOIN labels l ON l.project_id = t.project_id
WHERE t.title = 'Design database schema' AND l.name = 'backend'
ON CONFLICT (task_id, label_id) DO NOTHING;
```

### 21.2 Reading data

```sql
-- Board: number of tasks per status (enums sort in declaration order)
SELECT t.status, count(*) AS tasks
FROM tasks t
JOIN projects p ON p.id = t.project_id
WHERE p.code = 'API' AND t.deleted_at IS NULL
GROUP BY t.status
ORDER BY t.status;

-- Open tasks assigned to one user, most important first
SELECT p.code, t.title, t.status, t.priority, t.due_date
FROM tasks t
JOIN projects p ON p.id = t.project_id
JOIN users u    ON u.id = t.assignee_id
WHERE u.email = 'bob@example.com'
  AND t.deleted_at IS NULL
  AND t.status NOT IN ('done', 'cancelled')
ORDER BY t.priority DESC, t.due_date NULLS LAST;

-- Overdue tasks (matches the partial index tasks_open_due_date_idx)
SELECT title, due_date, current_date - due_date AS days_overdue
FROM tasks
WHERE deleted_at IS NULL
  AND status NOT IN ('done', 'cancelled')
  AND due_date < current_date
ORDER BY due_date;

-- Every task with its assignee and labels (LEFT JOINs keep tasks without them)
SELECT t.title,
       coalesce(u.full_name, '(unassigned)')            AS assignee,
       coalesce(string_agg(l.name, ', ' ORDER BY l.name), '') AS labels
FROM tasks t
LEFT JOIN users u        ON u.id = t.assignee_id
LEFT JOIN task_labels tl ON tl.task_id = t.id
LEFT JOIN labels l       ON l.id = tl.label_id
WHERE t.deleted_at IS NULL
GROUP BY t.id, t.title, u.full_name
ORDER BY t.title;

-- Project members with no open tasks (anti join)
SELECT u.full_name
FROM project_members pm
JOIN users u ON u.id = pm.user_id
WHERE NOT EXISTS (
    SELECT 1
    FROM tasks t
    WHERE t.assignee_id = pm.user_id
      AND t.project_id = pm.project_id
      AND t.deleted_at IS NULL
      AND t.status NOT IN ('done', 'cancelled')
);

-- Workload ranking (aggregate + window function)
SELECT u.full_name,
       count(t.id)                              AS open_tasks,
       rank() OVER (ORDER BY count(t.id) DESC)  AS workload_rank
FROM users u
LEFT JOIN tasks t ON t.assignee_id = u.id
                 AND t.deleted_at IS NULL
                 AND t.status NOT IN ('done', 'cancelled')
WHERE u.deleted_at IS NULL
GROUP BY u.id, u.full_name;

-- Three newest tasks per project (window function with PARTITION BY)
SELECT code, title, created_at
FROM (
    SELECT p.code, t.title, t.created_at,
           row_number() OVER (PARTITION BY t.project_id ORDER BY t.created_at DESC) AS rn
    FROM tasks t
    JOIN projects p ON p.id = t.project_id
    WHERE t.deleted_at IS NULL
) ranked
WHERE rn <= 3;

-- A task and all of its subtasks (recursive CTE)
WITH RECURSIVE tree AS (
    SELECT id, title, 0 AS depth
    FROM tasks
    WHERE title = 'Design database schema'
    UNION ALL
    SELECT c.id, c.title, tree.depth + 1
    FROM tasks c
    JOIN tree ON c.parent_task_id = tree.id
    WHERE c.deleted_at IS NULL
)
SELECT repeat('    ', depth) || title AS task
FROM tree;
```

### 21.3 Writing data

```sql
-- Complete a task and comment on it atomically
BEGIN;

UPDATE tasks
SET status = 'done', completed_at = now()
WHERE title = 'Set up CI pipeline' AND deleted_at IS NULL;

INSERT INTO comments (task_id, author_id, body)
SELECT t.id, u.id, 'Pipeline is green. Closing.'
FROM tasks t, users u
WHERE t.title = 'Set up CI pipeline' AND u.email = 'carol@example.com';

COMMIT;

-- The CHECK constraint rejects an inconsistent update:
UPDATE tasks SET status = 'done' WHERE title = 'Write API docs';
-- ERROR: new row for relation "tasks" violates check constraint
--        "tasks_completed_at_matches_status"

-- Soft delete and restore
UPDATE tasks SET deleted_at = now() WHERE title = 'Write API docs' RETURNING id, deleted_at;
UPDATE tasks SET deleted_at = NULL  WHERE title = 'Write API docs';

-- Take the next unassigned task safely when several workers run in parallel
BEGIN;
SELECT id, title
FROM tasks
WHERE status = 'todo' AND assignee_id IS NULL AND deleted_at IS NULL
ORDER BY priority DESC, created_at
LIMIT 1
FOR UPDATE SKIP LOCKED;
-- UPDATE tasks SET assignee_id = $1, status = 'in_progress' WHERE id = <selected id>;
COMMIT;
```

### 21.4 Pagination

```sql
-- OFFSET pagination: simple, but the database still reads and discards the skipped rows,
-- and rows shift if data changes between pages
SELECT id, body, created_at FROM comments
WHERE task_id = $1 AND deleted_at IS NULL
ORDER BY created_at, id
LIMIT 20 OFFSET 40;

-- Keyset pagination: continue after the last row of the previous page;
-- uses the (task_id, created_at) index and stays fast on any page
SELECT id, body, created_at FROM comments
WHERE task_id = $1
  AND deleted_at IS NULL
  AND (created_at, id) > ($2, $3)        -- last created_at and id seen
ORDER BY created_at, id
LIMIT 20;
```

### 21.5 Inspection and maintenance

```sql
-- Query plan with actual timings
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM tasks
WHERE assignee_id = (SELECT id FROM users WHERE email = 'bob@example.com')
  AND status = 'todo';

-- Table sizes including indexes and TOAST
SELECT relname, pg_size_pretty(pg_total_relation_size(relid)) AS total_size
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC;

-- How often each index has been used (0 = candidate for removal)
SELECT relname AS table_name, indexrelname AS index_name, idx_scan
FROM pg_stat_user_indexes
ORDER BY idx_scan;

-- Dead tuples and the last autovacuum per table
SELECT relname, n_live_tup, n_dead_tup, last_autovacuum
FROM pg_stat_user_tables;

-- Current connections and what they are running
SELECT pid, usename, state, now() - xact_start AS xact_age, query
FROM pg_stat_activity
WHERE datname = 'task_tracker';

-- Hidden MVCC columns
SELECT ctid, xmin, xmax, title FROM tasks;
```

---

## 22. psql Cheat Sheet

| Command | Action |
|---------|--------|
| `\l` | list databases |
| `\c dbname` | connect to a database |
| `\dn` | list schemas |
| `\dt` | list tables |
| `\d table` | describe a table: columns, indexes, constraints, triggers |
| `\d+ table` | as above, plus storage details and comments |
| `\di` | list indexes |
| `\dT+` | list types, including enum values |
| `\df` | list functions |
| `\du` | list roles |
| `\x` | toggle expanded (vertical) output |
| `\timing` | show execution time of each query |
| `\i file.sql` | run a SQL file |
| `\e` | edit the last query in `$EDITOR` |
| `\?` / `\h CREATE INDEX` | help for psql commands / SQL syntax |
| `\q` | quit |

---

## 23. Study Resources

**Documentation**

- [PostgreSQL Official Tutorial](https://www.postgresql.org/docs/current/tutorial.html)
- [PostgreSQL docs: Transactions](https://www.postgresql.org/docs/current/tutorial-transactions.html) and [Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html)
- [Use The Index, Luke](https://use-the-index-luke.com/): indexing for developers
- [PostgreSQL Exercises](https://pgexercises.com/): interactive SQL practice

**Video**

- Hussein Nasser, [PostgreSQL playlist](https://www.youtube.com/playlist?list=PLQnljOFTspQWGrOqslniFlRcwxyY94cjj). Topics covered in these notes:
  - connection pooling
  - database sharding
  - database partitioning
  - indexing in PostgreSQL vs MySQL
  - TOAST and large text fields
  - server-side cursors
  - running multiple instances in Docker
  - TLS/SSL
  - PostgreSQL 13 performance improvements
  - how exposed instances were hacked to mine cryptocurrency
- freeCodeCamp, "PostgreSQL Tutorial for Beginners" (YouTube full course; use selectively)
- Hussein Nasser's YouTube channel for deep dives on indexes, transactions and PostgreSQL internals
