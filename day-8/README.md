# Day 8: FastAPI Architecture

The Day 7 authenticated User API, refactored into layers: `api/`, `schemas/`, `services/`, `repositories/`, `db/` and `core/`. The endpoints do the same things as on Day 7, now under `/api/v1`, and the code is organised so each kind of work has one home.

The notes below explain each layer: why it exists, what belongs in it, and when adding an abstraction is or isn't worth it.

## Setup

Requirements: the PostgreSQL container from Day 3 and the `task_tracker_auth` database from Day 7. Day 8 changes the code, not the tables, so it uses the same database and migrations.

```bash
cd day-8
cp .env.example .env               # fill in DATABASE_URL and JWT_SECRET_KEY (command inside)
uv sync
uv run alembic upgrade head        # nothing to do if Day 7 already ran it
uv run fastapi dev                 # entrypoint is set in pyproject.toml; /docs has the Authorize button
uv run python -m app.make_admin you@example.com   # after registering: makes the first admin
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

Postman / Newman (server running, with an admin account):

```bash
npx newman run postman/layered-api.postman_collection.json \
  --env-var adminEmail=you@example.com --env-var adminPassword='your password'
```

## Structure

```text
app/
├── main.py              create_app(): lifespan, middleware, error handlers, routers, /health
├── make_admin.py        CLI: makes an existing user an admin (a second entry point, no HTTP)
├── api/                 HTTP only: turns requests into service calls and results into responses
│   ├── deps.py          reusable dependencies: settings, session, services, current user, paging
│   ├── errors.py        exception handlers: service errors -> status codes, 422, 409, 500
│   ├── middleware.py    timing + security headers on every response
│   └── v1/
│       ├── router.py    the /api/v1 router that includes the others
│       ├── auth.py      /auth/register, /auth/login
│       └── users.py     /users routes
├── services/            business rules and transactions; no FastAPI imports
│   ├── auth.py          AuthService: register, login, token -> user
│   └── user.py          UserService: who may read, change, delete and promote whom
├── repositories/        database queries; no rules, no commits
│   └── user.py          UserRepository
├── schemas/             Pydantic models: what the API accepts and returns
│   ├── user.py          UserRegister, UserUpdate, UserRead, RoleUpdate
│   └── auth.py          Token
├── db/                  database setup and tables
│   ├── models.py        SQLAlchemy models (Day 6/7 tables)
│   └── session.py       engine, SessionLocal, get_db, check_database
└── core/                used by every layer, depends on none of them
    ├── config.py        Settings (env / .env), API_V1_PREFIX
    ├── security.py      Argon2id hashing, JWT create/read
    └── exceptions.py    service errors (AppError and its kinds)
tests/
├── test_services.py     service unit tests: fake repository, mock session, no database
├── test_architecture.py layer imports, versioning, lifespan, error mapping via dependency overrides
└── test_auth.py, test_rbac.py, test_config.py, test_exposure.py, test_users.py   Day 7 API tests on /api/v1
postman/layered-api.postman_collection.json
```

There is no `utils/` folder: nothing in this app is a general helper that doesn't belong to a layer (note 19).

### How a request flows

```text
request
  │
  ▼  middleware (main.py)       CORS, security headers, timing: runs for every request
  ▼  router (api/v1/*.py)       matches /api/v1/users/{id}, validates path/query/body with schemas/
  ▼  dependencies (api/deps.py) session -> repository -> service, token -> CurrentUser
  ▼  route function             one line: service.get_user(current_user, user_id)
  ▼  service (services/)        rule: own account or admin? -> raises PermissionDeniedError
  ▼  repository (repositories/) select ... where id = ...
  ▼  database (db/)
  │
  ▲  response_model (UserRead)  ORM object -> JSON with only the public fields
  ▲  error handlers (api/errors.py)  PermissionDeniedError -> 403 {"detail": "..."}
response
```

### The rules each layer follows

| Layer | Does | Must not | May import |
|-------|------|----------|------------|
| `api/` | parse the request, call one service method, choose the status code, build the response | contain rules, run queries, commit | everything below |
| `services/` | business rules, permission checks, transactions (commit), audit log | import FastAPI, read `Request`, build HTTP errors | repositories, db, schemas, core |
| `repositories/` | build and run queries, return models | decide what is allowed, commit | db, core |
| `schemas/` | validate input, shape output | touch the database | core |
| `db/` | engine, sessions, tables | contain rules | core |
| `core/` | settings, security functions, error classes | import any layer above | nothing in `app` above it |

`tests/test_architecture.py` reads the imports of every file and fails if a layer imports a layer above it. For example, it fails if `services/` imports `fastapi`.

### What moved where (Day 7 → Day 8)

| Day 7 | Day 8 |
|-------|-------|
| `routers/users.py`: role checks, `db.get`, `select`, `commit`, `HTTPException` in the route | `api/v1/users.py` (one line per route) + `UserService` (rules, commit) + `UserRepository` (queries) |
| `routers/auth.py`: hashing, dummy hash, token creation in the route | `AuthService.register/login` + `core/security.py` |
| `security.py`: hashing, JWT, `get_current_user`, `require_admin` | `core/security.py` (pure functions), `api/deps.py` (`get_current_user`), `UserService._require_admin` |
| `HTTPException(403/404/400)` raised in routes and dependencies | domain errors in `core/exceptions.py`, mapped in `api/errors.py` |
| `IntegrityError` handler as the only conflict check | services check first (`EmailAlreadyRegistered`, `UserOwnsProjects`); the handler stays as a safety net for races |
| `database.py`, `models.py`, `config.py`, `schemas.py` | `db/session.py`, `db/models.py`, `core/config.py`, `schemas/user.py` + `schemas/auth.py` |
| exception handlers and middleware written in `main.py` | `api/errors.py`, `api/middleware.py`; `main.py` only wires them up |
| no startup/shutdown code | `lifespan`: database check at startup, `engine.dispose()` at shutdown |
| `/auth/...`, `/users/...` | `/api/v1/auth/...`, `/api/v1/users/...` (`/health` stays unversioned) |

## Endpoints

| Method | Path | Who | Success | Errors |
|--------|------|-----|---------|--------|
| GET | `/health` | public | 200 | |
| POST | `/api/v1/auth/register` | public | 201 + user | 409 email taken, 422 |
| POST | `/api/v1/auth/login` | public (form: `username` = email, `password`) | 200 + token | 401 |
| GET | `/api/v1/users/me` | logged in | 200 + own user | 401 |
| GET | `/api/v1/users?skip=&limit=` | admin | 200 + list | 401, 403, 422 |
| GET | `/api/v1/users/{user_id}` | own account or admin | 200 + user | 401, 403, 404, 422 |
| PATCH | `/api/v1/users/{user_id}` | own account or admin | 200 + user | 401, 403, 404, 409, 422 |
| DELETE | `/api/v1/users/{user_id}` | own account or admin | 204 | 401, 403, 404, 409 still owns projects |
| PATCH | `/api/v1/users/{user_id}/role` | admin, not on themselves | 200 + user | 400 own role, 401, 403, 404, 422 |

The request bodies, rules and messages are the same as on Day 7; see the Day 7 README for the security details.

## Assignment

| # | Task | How |
|---|------|-----|
| 1 | Separate concerns into dedicated modules | `api/` (HTTP), `schemas/` (API contract), `services/` (rules), `repositories/` (queries), `db/` (engine, session, tables), `core/` (config, security, exceptions); `main.py` only assembles the app. The import direction is enforced by a test |
| 2 | Move business logic out of route handlers | every route is one call to a service; permission checks (own account or admin, admin only, not your own role), the duplicate-email and owns-projects checks, hashing, login and token checks now live in `UserService` / `AuthService`; queries live in `UserRepository`; services decide when to commit |
| 3 | Clean dependency injection | `api/deps.py` is the only place that builds objects: `SessionDep` → `UserRepository(db)` → `UserService(db, repo)` / `AuthService(db, repo, settings)`; `CurrentUser` uses `AuthService`; reusable `Pagination` and `ClientIP`; services take their dependencies in the constructor (unit-tested with a fake repository); no circular imports because imports only point down |
| 4 | Custom exceptions and central error handling | `core/exceptions.py`: `AppError` with kinds (`AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `ConflictError`, `RuleViolationError`) and specific errors (`InvalidToken`, `UserNotFound`, `EmailAlreadyRegistered`, `UserOwnsProjects`, `CannotChangeOwnRole`...). `api/errors.py` maps kinds to 401/403/404/409/400, keeps the 422 handler, a generic 409 for database constraints and a plain JSON 500 |

Also covered from the day's topics: API versioning (`/api/v1`), lifespan (startup database check, shutdown pool cleanup), middleware in its own module, settings in `core/`, transaction boundaries in the service layer, and tests at three levels (service unit tests, API tests with dependency overrides, API tests on the real database).

## Hands-on results

Run against `task_tracker_auth` on the Day 3 PostgreSQL container, with `uv run fastapi run` (entrypoint from `pyproject.toml`).

| Check | Result |
|-------|--------|
| `uv run pytest -q` | 60 passed: the 38 Day 7 API tests (now on `/api/v1`) + 8 service unit tests + 14 architecture tests |
| Newman, `postman/layered-api.postman_collection.json` | 25 requests, 48 assertions, 0 failed (Day 7's 24 + "unversioned path is 404") |
| `ruff check` / `ruff format --check` | clean |
| `alembic check`, `downgrade -1` / `upgrade head` | models (now `app.db.models`) still match the database |
| Layer test, with a temporary `from fastapi import HTTPException` in `services/` | fails: `services/_probe.py imports fastapi` (file removed after) |
| Day 7 tests on the same database | still 38 passed |
| Server log of the Newman run | startup and shutdown lines, audit events; no password, token, hash or email |

Server log from that run (ids shortened):

```text
INFO app startup app=User API
INFO app.audit user_registered user=01a26274-08e9-...
WARNING app.audit login_failed ip=127.0.0.1
INFO app.audit login_ok user=01a26274-08e9-... ip=127.0.0.1
WARNING app.audit invalid_token reason=InvalidSignatureError ip=127.0.0.1
WARNING app.audit access_denied user=01a26274-08e9-... reason=admin_only
WARNING app.audit access_denied user=01a26274-08e9-... reason=other_account
INFO app.audit role_changed by=01a26273-fffa-... user=01a26274-08e9-... role=admin
INFO app.audit user_deleted by=01a26273-fffa-... user=01a26274-08e9-...
INFO app shutdown app=User API
```

On Day 7 the duplicate email in this run logged an `integrity_error`. On Day 8 the service sees the duplicate first, so the database error never happens.

## Notes

### 1. From `routes.py` + `models.py` to layers

A small app starts as a few files: routes that query the database directly, plus a models file. That is the right choice for a prototype or a CRUD app with no rules. It stops working as the app grows:

- **Rules get copied.** "Only admins can do X" is written in three routes, and one copy goes out of date.
- **Logic is tied to HTTP.** A CLI command, a background job or a second API version can't reuse a rule that lives inside a route function and raises `HTTPException`.
- **Tests get slow.** Checking one rule needs a server, a database and a token.
- **Changes spread.** A column rename touches every route that queries that table.

Layers fix this by giving each kind of work one home. The cost is more files and an extra hop on every call. The cost is worth it when there are real rules or more than one entry point. It is not worth it for a 3-endpoint script.

| Size | Structure that fits |
|------|---------------------|
| one file, a few routes, no rules | `main.py` |
| a few resources, simple CRUD | `routers/`, `models.py`, `schemas.py`, `crud.py` (like the Full Stack Template) |
| real business rules, several entry points, a team | `api/`, `services/`, `repositories/`, `schemas/`, `db/`, `core/` (this day) |
| several bounded areas (billing, users, tasks) | one package per feature, each with its own small layers inside |

### 2. Separation of concerns and the dependency rule

Separation of concerns means a module has **one reason to change**:

- `api/` changes when the HTTP contract changes.
- `services/` changes when a business rule changes.
- `repositories/` changes when queries or tables change.

The **dependency rule** keeps it working: imports only point *down* (`api → services → repositories → db`). `core/` and `schemas/` are shared, but they never import upwards.

- A service never imports FastAPI, so it can't build an HTTP response.
- A repository never imports a service, so it can't make decisions.

**Layered vs feature folders.** Layer folders (`services/user.py`, `services/auth.py`) are clear while there are few features. With many features, *feature* folders keep everything about one feature together, each with its own layers inside: `users/{router,service,repository,schemas}.py`. Both follow the same dependency rule.

### 3. What each layer is for

| Layer | Responsibility | Belongs here | Does not belong here |
|-------|----------------|--------------|----------------------|
| `api/` (routes) | translate HTTP ↔ Python | path/query/body parameters, `response_model`, status codes, dependencies, OpenAPI tags | `if user.role != "admin"`, `select(...)`, `commit()` |
| `api/deps.py` | build objects for a request | session, services, current user, pagination | rules (it only wires things together) |
| `services/` | what the app does and its rules | permissions, invariants ("can't change your own role"), several repository calls in one transaction, audit events, calling other systems | `Request`, `HTTPException`, SQL details |
| `repositories/` | how data is stored and found | `select`, joins, `exists()`, pagination queries, `add`/`delete` | permission checks, `commit()`, Pydantic schemas |
| `schemas/` | API contract | input validation (types, lengths, formats, `extra="forbid"`), output shape | database access, rules that need data ("email already used") |
| `db/` | persistence setup | engine, `sessionmaker`, `get_db`, tables, migrations | queries for one feature |
| `core/` | shared, no layer above | settings, password/JWT functions, error classes, logging setup | anything that imports `api/` or `services/` |
| `utils/` | small pure helpers used everywhere | date formatting, slug creation | a dumping ground for code without a home (note 19) |

**A quick check for a thin route:** if you deleted FastAPI and wrote a CLI instead, how much of the route would you have to rewrite? Only the parsing and the output should change. In this app, `make_admin.py` is that second entry point. It reuses `SessionLocal` and `UserRepository` without any HTTP.

### 4. Service layer vs repository layer

| | Service | Repository |
|---|---|---|
| Question it answers | **What** should happen, and is it allowed? | **How** is the data read or written? |
| Talks in | use cases: `change_role(actor, user_id, role)` | data: `get(id)`, `get_by_email(email)`, `owns_projects(id)` |
| Knows about | rules, permissions, transactions, other services | SQL, tables, indexes, the ORM |
| Raises | domain errors (`CannotChangeOwnRole`) | nothing on purpose (database errors bubble up) |
| Commits | yes: one commit at the end of a use case | no |
| Replaced in tests by | a stub service (API tests) | a fake in-memory repository (service tests) |
| Changes when | a business rule changes | a query, table or database changes |

Examples from this app:

- "A member may only read their own account" → **service** (`UserService.get_user`).
- "Find a user by email" → **repository** (`get_by_email`).
- "The email must look like an email" → **schema** (`EmailStr`).
- "The email must be unique" → **service** checks it for a clear message, and the **database** constraint guarantees it.
- "Who is calling?" → **api** dependency (`CurrentUser`), which delegates the token check to `AuthService`.

**Is a repository always needed?** No. SQLAlchemy's `Session` is already a repository and unit of work. A separate repository class pays off when:

- the same queries are used by several services;
- queries are complex (joins, filters, raw SQL) and deserve names;
- you want to unit-test services without a database.

For simple CRUD, functions in a `crud.py` (the Full Stack Template's choice) or even queries in the service are fine. A repository that only wraps `db.get` adds files and no value.

### 5. Where business logic belongs

Business logic is any decision that would still hold if HTTP didn't exist. Examples: "admins can't demote themselves", "a user who owns projects can't be deleted", "passwords are stored as Argon2id hashes".

| Check | Where it lives here | Why |
|-------|---------------------|-----|
| Shape of input (type, length, enum, no unknown fields) | `schemas/` (Pydantic) | Rejected before any code runs; documented in OpenAPI |
| Logged in? | `api/deps.py` (`get_current_user`, router-level dependency) | A property of the HTTP request (the header) |
| Allowed to do this to this resource? | `services/` (`_require_admin`, own-account check) | A rule; must apply to every entry point |
| Data-dependent rules (email taken, owns projects) | `services/` | Needs the repository; gives a clear message |
| Last line of defence (unique, foreign key, NOT NULL) | database constraints | The only check that is safe when requests run at the same time |

**Authorization in a dependency or in the service?**

- A dependency like Day 7's `require_admin` is good for coarse rules: "this whole router needs a token".
- Resource-level rules ("own account or admin") belong in the service. There they apply to every entry point and can be unit-tested.

This app keeps "needs a token" as a router dependency. All "who may do what" checks are in `UserService`.

### 6. Dependency injection patterns

Dependency injection (DI) means a function gets what it needs from outside instead of creating it. FastAPI's `Depends` does this per request. Plain constructor arguments do it for classes.

| Pattern | Example here | Use it for |
|---------|--------------|------------|
| Function dependency | `get_db`, `get_client_ip` | anything a route needs, built per request |
| `Annotated` alias | `SessionDep = Annotated[Session, Depends(get_db)]` | writing it once, reusing everywhere |
| Sub-dependencies | `get_current_user` → `AuthServiceDep` → `SessionDep` | building objects in steps; FastAPI solves the graph |
| Per-request cache | the session, service and user are built once per request even when asked for several times | sharing one session (one transaction) across all dependencies of a request |
| Class as a dependency | `Pagination` (`Depends()` with no argument uses the class itself) | grouping query parameters with shared limits |
| Path operation / router dependencies | `APIRouter(..., dependencies=[Depends(get_current_user)])` | checks whose value the route doesn't need; "deny by default" |
| Global dependencies | `FastAPI(dependencies=[...])` | rare: every route of the app, e.g. an API key on an internal service |
| Dependency with `yield` | `get_db` | setup + guaranteed cleanup (close the session) |
| Constructor injection (plain Python) | `UserService(db, repo)` | services and repositories: easy to build in tests with fakes |
| Overrides | `app.dependency_overrides[get_user_service] = ...` | tests: replace a dependency and all its sub-dependencies |

Choices made here:

- **Services don't use `Depends` themselves.** They are plain classes, and `api/deps.py` builds them. This keeps FastAPI out of the service layer. `deps.py` is the *composition root*: the one place that knows how objects are wired together.
- **No DI container library.** FastAPI's `Depends` plus constructors are enough at this size (note 19).
- `use_cache=False` exists for the rare case where a dependency must run twice in one request.

### 7. Managing database sessions

| Object | How many | Lifetime | Here |
|--------|----------|----------|------|
| Engine (connection pool) | one per process | app start → app stop | `db/session.py` `engine`, disposed at shutdown |
| Session (unit of work) | one per request | request start → request end | `get_db` with `yield` |
| Connection | borrowed from the pool by the session | while the session needs it | returned when the session closes |

- **One session per request.** All dependencies and the service share it, thanks to the per-request cache, so the request has one transaction. A global session would mix the transactions of concurrent requests. A session per repository call would split one use case across many transactions.
- `with SessionLocal() as session: yield session` closes the session even if the route raises an error. Closing rolls back anything not committed.
- **Cleanup timing.** In FastAPI 0.165 a `yield` dependency has `scope="request"` by default, so its cleanup runs *after the response is sent*. `Depends(..., scope="function")` runs it before the response. This is why the commit is not done in `get_db` (note 8).
- **Sync routes run in a thread pool.** FastAPI runs `def` routes and dependencies in worker threads. A session is not thread-safe, but one request uses its session from one call at a time, which is safe. Never share a session between requests.
- **Background tasks** run after the response, so they should open their own session (`with SessionLocal() as db:`) instead of reusing the request's.
- `pool_pre_ping=True` checks a pooled connection before using it, so a connection the database closed overnight doesn't fail a request.

### 8. Transaction management

Who calls `commit()`?

| Option | Pros | Cons |
|--------|------|------|
| Route commits (Day 6/7) | simple | rules and persistence mixed into HTTP code; easy to forget |
| Repository commits after each call (Full Stack Template's `crud.py`) | simple CRUD | two repository calls in one use case become two transactions; a failure halfway leaves half the change |
| **Service commits once per use case (this day)** | the use case is the transaction: all of it or none of it | the service must remember to commit; tests check it with a mock session |
| `get_db` commits after `yield` if nothing failed | no commit calls in code | with the default request scope the commit runs *after the response is sent*. The client could get 200 for a write that then fails, and a commit error can't become a 409. It also hides the boundary |
| Unit of Work class (`with uow: ...; uow.commit()`) | explicit and testable, groups several repositories | another abstraction; worth it with many repositories |

Details:

- **`flush` vs `commit`.** `flush()` sends the SQL inside the open transaction; the database checks constraints and fills server defaults. `commit()` makes the transaction permanent. Repositories may flush, but only services commit.
- **Rollback.** If anything raises before `commit()`, nothing is saved: the session is rolled back when `get_db` closes it. `test_update_commits_only_valid_changes` checks that a failed rule never reaches `commit()`.
- **After commit.** `expire_on_commit=True` (the default) marks the loaded objects as stale, so the next attribute read reloads them. That's why `updated_at` is fresh. `refresh(user)` reloads right away.
- **Check-then-act races.** Two requests can both see "email free" and both insert. The unique constraint makes one fail. `integrity_error_handler` turns that into a plain 409 without schema details. `test_database_errors_dont_reveal_the_schema` simulates a race by skipping the owns-projects check, so the foreign key refuses the delete instead.
- Isolation level, `SELECT ... FOR UPDATE` and retries matter for counters and balances. A simple user API doesn't need them.

### 9. Database access patterns

| Pattern | What it looks like | Good for | Watch out for |
|---------|--------------------|----------|---------------|
| Queries in routes | `db.scalars(select(User))` in the route | prototypes | rules and queries copied across routes |
| CRUD functions | `crud.get_user_by_email(session=..., email=...)` | small/medium apps; the Full Stack Template | grows into one huge file; commits inside each function |
| **Repository class** | `UserRepository(db).get_by_email(email)` | named queries, swap in a fake for tests | becomes a thin wrapper if the queries are trivial |
| Generic repository | `BaseRepository[T]` with `get/list/add/delete` for every model | many near-identical tables | hides the real queries; every model gets methods it doesn't need |
| Active Record | `user.save()` (Django ORM, SQLModel style) | simple CRUD | models know about the database session; hard to test without one |
| Raw SQL / query builder | `text("SELECT ...")` | reports, complex queries, performance | no ORM help; always use bound parameters |

Practices used here:

- Ask the database for exactly what is needed. `owns_projects` uses `SELECT EXISTS(...)` instead of loading every project.
- Lists are always paginated (`limit` ≤ 100) with a stable `ORDER BY`.
- Watch for **N+1 queries**: loading a list, then one extra query per row through a relationship. Use `selectinload()` / `joinedload()` when a response needs related rows.
- Repositories return models (or `None`). The service decides what "not found" means.

### 10. Pydantic schemas vs ORM models

| | Pydantic schema (`schemas/`) | SQLAlchemy model (`db/models.py`) |
|---|---|---|
| Describes | the API contract: what clients send and receive | a database table |
| Lifetime | one request | as long as the session tracks it |
| Has | validation (lengths, `EmailStr`, `Literal`, `extra="forbid"`) | columns, constraints, relationships, server defaults |
| Several per resource | yes: `UserRegister` (in), `UserUpdate` (partial in), `UserRead` (out) | one per table |
| Danger if mixed | returning the model directly could send `password_hash` | accepting the model as input lets clients set `role` or `id` (mass assignment) |

- **Input:** the route receives a schema and the service maps it to a model (`User(**data.model_dump(exclude={"password"}), password_hash=...)`).
- **Output:** the service returns a model and `response_model=UserRead` (with `from_attributes=True`) copies only the public fields.
- **SQLModel** (used by the Full Stack Template) lets one class be both, with `table=True`. That means less code, but the API contract and the table change together. Keeping them separate is clearer once they differ, as they do here (`password_hash`, `deleted_at`).
- Services may take schemas as input. They are already-validated data objects. The service still must not depend on HTTP details.

### 11. Configuration management

- **One `Settings` class** (pydantic-settings) in `core/config.py`. Values come from environment variables, then `.env`. Every value is typed and validated at startup: a 10-character `JWT_SECRET_KEY` or `"*"` in `CORS_ORIGINS` stops the app.
- **Secrets have no defaults** and use `SecretStr`, so they print as `**********`.
- **`@lru_cache` on `get_settings()`** reads the environment once. Routes get settings through `SettingsDep`, which tests can override. Module-level code (the engine) calls `get_settings()` directly.
- **One codebase, many environments.** The same image runs locally, in tests and in production; only the environment differs (12-factor app). Don't use `if ENV == "prod"` branches in the code. Use settings like `cors_origins` and `access_token_expire_minutes`.
- **Constants vs settings.** `API_V1_PREFIX` is a constant: changing it is a code change that breaks clients, not a deployment choice. Settings are for values that differ between environments.
- `.env` is git-ignored. `.env.example` lists every variable with placeholders.

### 12. Application lifecycle: startup and shutdown

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    check_database()  # startup: before the first request
    yield  # the app serves requests
    engine.dispose()  # shutdown: after the last request
```

- **Startup** is for things every request needs: opening pools and clients, loading an ML model, checking that the database is reachable. If startup fails, the app doesn't start (tested in `test_app_refuses_to_start_without_a_database`). A container orchestrator then sees the failure immediately, not on the first user request.
- **Shutdown** releases what startup opened: database pools, HTTP clients, flushing buffers.
- **Don't run migrations or create tables at startup** in production. With several workers they would all try at once. Run `alembic upgrade head` as a separate deploy step.
- **`@app.on_event("startup")` is deprecated.** If `lifespan=` is set, those handlers are ignored.
- **Newer FastAPI has lifespan dependencies.** `Depends(resource, scope="lifespan")` creates a resource at startup and injects it into routes. The installed 0.165.2 only accepts `"function"` and `"request"` scopes (checked in `fastapi/params.py`), so this app uses the `lifespan=` context manager.
- **Each worker process runs its own lifespan.** With `--workers 4` there are 4 engines and 4 pools.
- **In tests**, `with TestClient(app):` runs startup and shutdown; a plain `TestClient(app)` skips them. The `client` fixture uses `with`, and the dependency-override tests skip the lifespan because they need no database.

### 13. Error handling and custom exceptions

**Why not raise `HTTPException` in services?**

- It ties the rule to HTTP: a CLI can't use it.
- It spreads status-code choices across the code.
- It hides intent: `UserOwnsProjects` says what happened, `HTTPException(409)` doesn't.

The hierarchy in `core/exceptions.py`:

```text
AppError
├── AuthenticationError   -> 401  InvalidCredentials, InvalidToken
├── PermissionDeniedError -> 403
├── NotFoundError         -> 404  UserNotFound
├── ConflictError         -> 409  EmailAlreadyRegistered, UserOwnsProjects
└── RuleViolationError    -> 400  CannotChangeOwnRole
```

- Services raise the **specific** error. `api/errors.py` maps the **kind** to a status code, so a new error class only needs the right parent. Starlette looks up a handler by walking the exception's class hierarchy (MRO), so one handler for `AppError` catches all of them.
- `InvalidToken` carries a `reason` (e.g. `ExpiredSignatureError`) for the audit log. The client only sees "Could not validate credentials".
- Every error has the same JSON shape, `{"detail": ...}`, as FastAPI's own errors. RFC 9457 (Problem Details, `application/problem+json`) is a standard alternative for larger APIs.

| Error | Where it is handled | Response |
|-------|---------------------|----------|
| Service error (`AppError`) | `app_error_handler` | 400/401/403/404/409 + message (+ `WWW-Authenticate: Bearer` on 401) |
| Invalid request (`RequestValidationError`) | `validation_error_handler` | 422 without the rejected `input` (no echoed passwords) |
| Database constraint (`IntegrityError`) | `integrity_error_handler` | 409 "Conflicts with existing data"; constraint name only in the log |
| Anything else (a bug) | `unhandled_error_handler` | 500 "Internal server error"; the traceback goes to the server log |
| `HTTPException` (FastAPI's own, e.g. missing token) | FastAPI's default handler | its status + detail |

How the handlers sit in the middleware stack:

- `Exception`/500 handlers run in Starlette's `ServerErrorMiddleware`. That is the **outermost** layer, outside user middleware, so the 500 response doesn't get the security headers (checked).
- All other handlers run inside the user middleware, so 4xx error responses do get them.
- After sending the 500, Starlette re-raises the error so the server logs the traceback.

### 14. Reusable dependencies

| Dependency | Used by | What it saves |
|------------|---------|---------------|
| `SessionDep` | services, `get_current_user` | one session per request, closed after the request |
| `SettingsDep` | `get_auth_service`, `/health` | cached settings, overridable in tests |
| `AuthServiceDep`, `UserServiceDep` | routes | wiring of repository + session + settings in one place |
| `CurrentUser` | every protected route | token parsing, signature/expiry check, user lookup |
| `ClientIP` | login, `get_current_user` | the same IP logic for the audit log |
| `PaginationDep` | list routes | the same `skip`/`limit` limits on every list |

A dependency is worth extracting when the same parameters or checks appear in two or more routes. A dependency used once is just an indirection.

### 15. Middleware

Middleware wraps **every** request and response, before routing and after the route. Use it for cross-cutting work that doesn't depend on which route runs: timing, security headers, CORS, GZip, request ids, trusted hosts.

| | Middleware | Dependency |
|---|---|---|
| Runs for | every request (including 404s and docs) | only routes that declare it |
| Knows the route and its parameters | no | yes |
| Can change the response | yes (headers, body) | only through the route |
| Good for | headers, timing, CORS, compression, request ids | auth, sessions, pagination, permissions |

- **Order.** The last middleware added is the outermost. Here `add_response_headers` is added after CORS, so CORS preflight answers also get the headers.
- **Three ways to write one:**
  - `@app.middleware("http")` / `app.middleware("http")(func)`: Starlette's `BaseHTTPMiddleware`. Simple, used here.
  - A pure ASGI class: faster, and works with streaming. Use it for heavy traffic.
  - A ready-made class added with `app.add_middleware(...)` (CORS, GZip, TrustedHost, HTTPSRedirect).
- `yield` dependency cleanup runs *after* the middleware, and background tasks run after all middleware.
- Middleware should be cheap and must not contain business rules. It can't easily see the current user, and it runs for every route.

### 16. API versioning

| Strategy | Example | Pros | Cons |
|----------|---------|------|------|
| **URL path (used here)** | `/api/v1/users` | visible, easy to route, cache and test; clear in docs and logs | the version is in every URL |
| Header | `X-API-Version: 2` | clean URLs | invisible in links and logs; harder to test in a browser |
| Query parameter | `/users?version=2` | easy to try | mixes with real filters; caching issues |
| Media type | `Accept: application/vnd.app.v2+json` | "pure" REST | hardest for clients and tools |
| No versions, only additive changes | evolve one API carefully | no duplicated code | needs discipline; breaking changes become impossible |

- **Bump the version only for breaking changes:** removing or renaming a field, changing a type or meaning, adding a required input. Adding an optional field or a new endpoint is not breaking.
- **One router per version.** `api/v1/router.py` holds version 1. A `v2` package can reuse the same services, so business rules aren't duplicated, and the two run side by side while clients move. Old versions get a deprecation notice (e.g. a `Deprecation` / `Sunset` header) and a removal date.
- **What isn't versioned:** `/health` is for infrastructure and never changes shape. `/docs` documents all versions.

### 17. Avoiding circular imports

A circular import happens when module A imports B and B imports A, directly or through others. Python then sees a half-initialised module and fails with `ImportError: cannot import name ...`.

How this structure avoids them:

1. **Imports only point down.** `api → services → repositories → db → core`, checked by `test_layers_only_import_downwards`. A cycle would need an upward import, which the test rejects.
2. **`core/` imports nothing from the app** except other `core` modules. Settings, security and errors can be used anywhere.
3. **The composition root is at the top.** `api/deps.py` imports services and repositories; they never import it back. `main.py` imports `api/`, never the other way.
4. **Models reference each other by name.** `from __future__ import annotations` plus `relationship(back_populates=...)` with string class names (`foreign_keys="Task.reporter_id"`) avoids import order problems inside `db/models.py`.
5. **For type hints only,** `if TYPE_CHECKING: from ... import X` imports nothing at runtime (not needed here).
6. **Moving shared code down** (e.g. `Email` and `Role` into `schemas/user.py`) is better than a lazy import inside a function, which only hides the cycle.

On Day 7, `security.py` mixed pure functions (hashing, JWT) with dependencies that needed the database, so importing `hash_password` also created the engine. Now `core/security.py` depends on nothing above it, and the dependencies live in `api/deps.py`.

### 18. Testing architecture and mocking

| Level | File | What is real | What is replaced | Speed | Catches |
|-------|------|--------------|------------------|-------|---------|
| Service unit tests | `test_services.py` | services, hashing, JWT | repository → `FakeUserRepository` (a dict); session → `Mock(spec=Session)` | ms | rule mistakes, missing commit, commit on failure |
| API tests with overrides | `test_architecture.py` | routing, dependencies, error handlers | `get_user_service` → stub raising each error; `get_current_user` → fixed user | ms, no database | wrong status codes, error shape, leaks in 500s |
| API tests on the real database | `test_auth.py`, `test_rbac.py`, `test_users.py`, ... | everything | nothing (PostgreSQL, real tokens) | ~5 s total | wiring, SQL, constraints, migrations, the whole flow |
| Structure tests | `test_architecture.py` | source files | nothing | ms | upward imports, unversioned routes, lifespan |
| Contract run | Newman collection | a running server | nothing | 1 s | what a real client sees |

- **Fakes vs mocks.** A *fake* (the dict repository) is a small working implementation: tests check results ("the user's role is now admin"). A *mock* (`Mock(spec=Session)`) records calls: tests check interactions ("`commit` was not called"). Use fakes for data and mocks for side effects. `spec=` makes the mock fail if a method that `Session` doesn't have is called.
- **`app.dependency_overrides`** replaces a dependency *and all its sub-dependencies*. Overriding `get_user_service` means no session and no database are created. Always clear it after the test (`try/finally`).
- **Don't mock what you don't own** in integration tests. The real-database tests catch SQL and constraint errors that a fake repository can't. Fakes are for speed in unit tests, not a replacement.
- **The test pyramid:** many fast unit tests, fewer slower integration tests, a few end-to-end runs. Here the end-to-end tests came first (Day 7) and were kept. They prove the refactor changed no behaviour.

### 19. When to abstract, and when not

An abstraction pays off when it removes duplication that already exists, isolates something likely to change, or makes something testable that wasn't. Otherwise it is just indirection.

- **Rule of three:** copy once, and extract on the third use.
- **YAGNI** ("you aren't gonna need it"): don't build for a future requirement that nobody has asked for.

Decisions for this app:

| Abstraction | Added? | Why |
|-------------|--------|-----|
| Service classes | yes | real rules (permissions, own role, owns projects), two entry points (API + CLI), unit tests |
| `UserRepository` | yes | queries used by both services and the CLI; lets services be tested with a fake |
| Domain exceptions + central handlers | yes | rules without HTTP; one place decides status codes |
| `api/v1/` | yes | the assignment topic; cheap now, expensive to add once clients exist |
| Generic `BaseRepository[T]` | no | one repository; a generic base would hide the few real queries |
| Repository interface (`Protocol`/ABC) | no | Python's duck typing already lets the fake stand in; one real implementation |
| Unit of Work class | no | one repository per use case; the session already is a unit of work |
| DI container library | no | `Depends` + constructors cover it |
| `utils/` folder | no | nothing generic yet; an empty or catch-all `utils/` hides where code belongs |
| Separate internal DTOs between service and repository | no | the ORM model is fine inside the app; schemas guard the edges |
| Async SQLAlchemy | no | sync routes run in a thread pool; async adds complexity without a measured need |
| Project/Task services | no | there are no project or task endpoints yet |

### 20. Avoiding over-engineering

Warning signs:

- A layer only passes calls through, e.g. a service method that just returns `repo.get(id)` with no rule. One pass-through for consistency is fine; a whole layer of them is not.
- Interfaces with exactly one implementation and no test double.
- "Manager", "Helper" or "Base" classes nobody can explain in one sentence.
- Changing one field touches six files.
- A new teammate can't find where a rule lives.

What to do instead:

- Start flat, and add a layer when the pain appears: duplicated rules, slow tests, a second entry point.
- Keep layers thin. A service method can be three lines if that's all the rule is.
- Prefer functions and plain classes to frameworks.
- Write down the rules (the layer table above) and enforce them with a test. A test is better than a convention people forget.

### 21. Compared with the FastAPI Full Stack Template

The [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template) is maintained by FastAPI's author. Its `backend/app` has:

- `api/routes/*.py` (thin-ish routes), `api/deps.py` (`SessionDep`, `CurrentUser`), `api/main.py` (includes the routers).
- `core/config.py`, `core/security.py`, `core/db.py`.
- `crud.py`, `models.py` (SQLModel: tables and schemas together), `utils.py`, and `alembic/`.
- `main.py` mounts `api_router` under `settings.API_V1_STR` (`/api/v1`).

| | Template | This app |
|---|---|---|
| Versioning | `/api/v1` prefix from settings | `/api/v1` prefix (constant) |
| Session dependency | `SessionDep` in `api/deps.py` | same |
| Data access | `crud.py` functions that commit | `UserRepository` without commits; services commit |
| Business rules | in routes and `deps.py` (e.g. "email exists" → `HTTPException(400)` in the route, superuser check as a dependency) | services, with domain exceptions |
| Models vs schemas | SQLModel classes do both | SQLAlchemy models + separate Pydantic schemas |
| Errors | `HTTPException` in routes and deps | `AppError` hierarchy + central handlers |
| Startup | `scripts/prestart.sh` runs `alembic upgrade head` and `initial_data.py` (first superuser) before the server starts | lifespan checks the database; `make_admin` CLI creates the first admin |

The template deliberately stays simpler: it has no service or repository layer, because its CRUD has few rules. That is a valid choice and a good reminder not to over-engineer. This app adds the service layer because its permission rules and the CLI justify it.

## Resources

Assignment docs:

- [FastAPI: Bigger Applications - Multiple Files](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [FastAPI: Dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) (and [classes as dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/classes-as-dependencies/), [sub-dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/sub-dependencies/), [dependencies with yield](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/), [global dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/global-dependencies/))
- [FastAPI: Middleware](https://fastapi.tiangolo.com/tutorial/middleware/) and [Advanced Middleware](https://fastapi.tiangolo.com/advanced/middleware/)
- [FastAPI: Lifespan Events](https://fastapi.tiangolo.com/advanced/events/) (the current docs also have [Lifespan Dependencies](https://fastapi.tiangolo.com/advanced/lifespan/), newer than the installed 0.165.2)
- [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template) (read: `backend/app/main.py`, `api/main.py`, `api/deps.py`, `api/routes/users.py`, `core/db.py`, `crud.py`)

Also read:

- [FastAPI: Handling Errors](https://fastapi.tiangolo.com/tutorial/handling-errors/) (custom exception handlers, overriding the defaults)
- [FastAPI: Testing Dependencies with Overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [FastAPI: Settings and Environment Variables](https://fastapi.tiangolo.com/advanced/settings/)
- [Starlette: Middleware](https://starlette.dev/middleware/) and [Exceptions](https://starlette.dev/exceptions/)
- [SQLAlchemy: Session Basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) (session lifecycle, "when do I construct a Session, when do I commit it")
- [Architecture Patterns with Python (Cosmic Python)](https://www.cosmicpython.com/book/preface.html), chapters on Repository, Service Layer and Unit of Work
- [The Twelve-Factor App: Config](https://12factor.net/config)
- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457)

None of these are published as PDFs, so there is no `docs/` folder this day.
