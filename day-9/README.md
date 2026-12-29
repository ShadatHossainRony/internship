# Day 9: Testing & Quality

A full test suite for the Day 8 layered User API. `app/` is unchanged from Day 8; this day is about `tests/`.

- **157 tests** covering core, services, repositories, database, API, auth, RBAC, validation and errors. They run in **3.5 s** with **100% line and branch coverage**.
- They use a **dedicated test database** (`task_tracker_auth_test`), created and migrated automatically. Every test runs inside a **transaction that is rolled back**, so nothing is left behind.
- They use the tool that fits each layer: fakes and mocks for services, the real PostgreSQL for repositories, `TestClient` with **dependency overrides** for the API.
- Several tests guard against regressions: a past bug, N+1 queries, and migrations that don't match the models.

## Setup

Requirements: the PostgreSQL container from Day 3 and a `.env` like Day 8's. The tests create `<database>_test` on the same server, so the role in `DATABASE_URL` needs the right to create databases.

```bash
cd day-9
cp .env.example .env                 # fill in DATABASE_URL and JWT_SECRET_KEY
uv sync
uv run pytest                        # everything: 157 tests
uv run pytest -m "not db"            # the 86 tests that don't need PostgreSQL (1 s)
uv run pytest --cov                  # with coverage; fails under 95%
uv run pytest tests/api -k rbac -v   # one area, verbose
uv run pytest --lf                   # only the tests that failed last time
uv run ruff check . && uv run ruff format --check .
```

The app runs exactly as on Day 8 (`uv run fastapi dev`, `postman/layered-api.postman_collection.json`).

## Test layout

The folders mirror `app/`, so the tests for a file are easy to find.

```text
tests/
├── conftest.py              test database, db session, clients, user/token fixtures, "db" marker
├── helpers.py               PASSWORD, register_payload(), token_with(), bearer()
├── core/                    pure functions: no database, no HTTP
│   ├── test_security.py     Argon2 hashing and rehash, JWT round trip, 9 kinds of bad token
│   └── test_config.py       secrets required, unsafe values refused, values from the environment
├── services/                business rules: fake repository + mock session, no database
│   ├── conftest.py          FakeUserRepository; member/admin/make_user as plain objects
│   ├── test_auth_service.py register, login, dummy hash, rehash, soft delete, audit log
│   └── test_user_service.py who may read/change/delete/promote whom; commit only on success
├── repositories/            the SQL, against the real test database
│   └── test_user_repository.py  queries, ordering, paging, defaults, constraints, cascades
├── db/
│   └── test_database.py     migrations match the models, rollback isolation, real get_db
├── api/                     HTTP through TestClient
│   ├── test_auth.py         register, login, token lifetime, 401s, bad tokens   (test DB)
│   ├── test_users.py        list/get/update/delete end to end                    (test DB)
│   ├── test_rbac.py         permission matrix: role × target × method            (test DB)
│   ├── test_exposure.py     no secrets in responses or logs, schema-free 409     (test DB)
│   ├── test_queries.py      N+1 guard                                            (test DB)
│   ├── test_validation.py   15 kinds of 422; rejected requests reach no service  (no DB)
│   ├── test_errors.py       custom exceptions → status codes, 409, 500           (no DB)
│   └── test_middleware.py   security headers, CORS                               (no DB)
├── test_architecture.py     layer import rules, versioning, lifespan
└── test_make_admin.py       the CLI entry point
```

| Folder | Tests | Database | What is replaced |
|--------|------:|----------|------------------|
| `core/` | 22 | no | nothing (pure functions) |
| `services/` | 23 | no | repository → `FakeUserRepository`, session → `Mock(spec=Session)` |
| `repositories/` | 9 | test DB | nothing |
| `db/` | 3 | test DB | nothing |
| `api/` (test DB) | 58 | test DB | `get_db` → the rolled-back test session |
| `api/` (no DB) | 33 | no | services → `create_autospec` mocks, current user → fixed admin |
| root | 9 | 1 of 9 | `check_database` / `engine.dispose` in the lifespan tests; `SessionLocal` in the CLI test |

## How the test database works

1. **Its own database.** `tests/conftest.py` sets `DATABASE_URL` to `<name>_test` *before* the app is imported, because `app/db/session.py` creates the engine at import time. If the name already ends in `_test` (as in CI), it is used as is. The `database` fixture refuses to run against any other name.
2. **Created and migrated once per run.** The session-scoped `database` fixture creates the database if it's missing and runs `alembic upgrade head`. The schema is built by the same migrations as production, not by `create_all()`.
3. **One transaction per test, rolled back.** The `db` fixture opens a connection, begins a transaction and binds a `Session` with `join_transaction_mode="create_savepoint"`. When the code under test calls `commit()`, only a savepoint is released, so services keep their real commits:

```text
engine.connect()
└─ BEGIN                                   db fixture: the test's transaction
   ├─ SAVEPOINT 1 … RELEASE                make_user(): db.commit()
   ├─ SAVEPOINT 2 … RELEASE                request: UserService commits
   ├─ SAVEPOINT 3 … ROLLBACK TO            request that only read, or failed
   └─ ROLLBACK                             teardown: nothing reaches the database
```

4. **The API uses the same session.** The `client` fixture overrides `get_db` with a generator that yields `db`. It does two things around each request:
   - **Before:** calls `db.expire_all()`, so each request starts like a new session and reads from the database, not from objects cached earlier in the test.
   - **After:** calls `db.rollback()`, like closing the real session, so a failed request can't break the next one.
5. **Nothing to clean up.** Tests never delete their own rows, and a test that crashes still rolls back. After all the runs below, both databases have 0 users, projects and memberships.

```python
@pytest.fixture
def db(database) -> Session:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(connection, join_transaction_mode="create_savepoint")
        yield session
        session.close()
        transaction.rollback()
```

## Fixtures

| Fixture | Scope | Gives | Built on |
|---------|-------|-------|----------|
| `database` | session | test DB exists and is at `head` | |
| `db` | function | `Session` in a transaction rolled back after the test | `database` |
| `client` | function | `TestClient` on the whole app, `get_db` → `db`, lifespan runs | `db` |
| `mock_user_service`, `mock_auth_service` | function | `create_autospec` mocks: wrong call signatures fail | |
| `offline_client` | function | `TestClient` with mocked services and a fixed admin caller: no database, no lifespan | the two mocks |
| `password_hash` | session | Argon2 hash of `PASSWORD`, computed once | |
| `make_user` | function | factory: saves a user, any field overridable (`role=`, `created_at=`, `deleted_at=`) | `db`, `password_hash` |
| `member`, `admin` | function | one saved member / admin | `make_user` |
| `auth_headers` | function | factory: `{"Authorization": "Bearer …"}` with a real signed token, no login request | |
| `users`, `session`, `user_service`, `auth_service` (in `services/`) | function | fake repository, mock session, real services built on them | |
| `make_user`, `member`, `admin` (in `services/`) | function | same names, but unsaved objects in the fake repository | `users`, `password_hash` |

`pytest_collection_modifyitems` in the root conftest adds the `db` marker to every test whose fixtures include `database`. This makes `-m "not db"` and `-m db` work, and the selection can never be out of date.

## Assignment

| # | Task | How |
|---|------|-----|
| 1 | Fixtures and a dedicated test database | `task_tracker_auth_test`, created and migrated by the session fixture `database`. The `db` fixture isolates each test with transaction + savepoint rollback. Reusable fixtures: users (`make_user`, `member`, `admin`), tokens (`auth_headers`, plus `token_with()` for crafted tokens), `TestClient` (`client` on the test DB, `offline_client` with mocks) |
| 2 | Repositories and services tested separately | `tests/repositories/`: `UserRepository` against PostgreSQL, covering lookups, case handling, ordering, paging, `exists()`, server defaults (`uuidv7`, role), unique email, foreign key, cascade, and no commits. `tests/services/`: both services with `FakeUserRepository` and `Mock(spec=Session)`, covering every rule, commit or no commit, audit log lines, and the dummy hash and rehash paths via `monkeypatch` |
| 3 | API endpoints, auth, validation and error responses | `tests/api/` with `TestClient`. **JWT:** missing token, expired, wrong key, `alg: none`, malformed, unknown user, soft-deleted user, settings override for the token lifetime. **RBAC:** a 6×3 matrix for the account routes, a 5-row table for the role route, admin-only listing, role claim ignored, a role change applying to an existing token. **Validation:** 15 named 422 cases that never reach a service. **Custom exceptions:** each error mapped to its status code through a mocked service, every error class has a kind, generic 409, plain 500 |

Also covered from the day's topics: markers, parametrization (stacked, `pytest.param` with ids, `request.getfixturevalue`), monkeypatching, unit vs integration split, regression tests, an N+1 query guard, coverage with a threshold, random-order runs for flakiness, and how external services would be faked (note 13).

## Hands-on results

| Check | Result |
|-------|--------|
| `uv run pytest` | 157 passed in 3.5 s |
| `uv run pytest -m "not db"` with `DATABASE_URL` pointing at a closed port | 86 passed in 1.1 s: these tests really don't need PostgreSQL |
| `uv run pytest -m db` | 71 passed in 2.6 s |
| `uv run pytest --cov` | 100% (484 statements, 28 branches); `fail_under = 95` |
| Random order (`pytest-randomly`, seeds 11, 22, 33) | 157 passed each time: no test depends on another |
| Rows left after all the runs | 0 users, 0 projects, 0 memberships in both `task_tracker_auth` and `task_tracker_auth_test` |
| Hashing the password per user instead of once (`password_hash` session fixture) | 10.8 s instead of 3.5 s |
| Slowest tests (`--durations`) | the ones that really run Argon2 (log-in tests, 0.1–0.2 s) |
| `ruff check` / `ruff format --check` | clean |

### Does the suite catch regressions?

I broke the app on purpose five times, ran the suite, and restored the code each time:

| Broken on purpose | Failed |
|-------------------|--------|
| `User.memberships` without `cascade`/`passive_deletes` (the Day 6 bug) | the repository regression test and the API owner/member delete test |
| `list_users` touches `user.projects` for each user (N+1) | `test_listing_users_runs_a_fixed_number_of_queries` |
| Admin check removed from `change_role` | the RBAC `member-self-403` case and the service test `member-member` |
| 422 handler stops removing `input` | all 15 validation cases and the no-echo test (16) |
| Model column added without a migration | `test_migrations_match_the_models`, which names the missing column; the other 63 database tests that query users fail too |

In the third probe, a member changing *someone else's* role still got 403, from `get_user`'s own-account check. The service has two layers of protection, and the tests show both.

### Found while writing the tests

- **Cached objects in the shared session changed the query count.** The first version of the N+1 test counted 1 SELECT on one request and 2 on the next. The current user was sometimes still cached in the shared test session, so loading it needed no query. In production every request has a new session and runs 2. The fix is in the fixture, not the test: `db.expire_all()` at the start of each request.
- **`now()` is the transaction's start time.** Inside one test, every row has the same `created_at`, so "ordered by `created_at`" is undefined, and a test that relied on it would fail at random. The ordering tests set `created_at` explicitly.
- **CORS:** for an allowed origin, Starlette still sends `access-control-allow-origin` when the preflight asks for a method or header the API doesn't allow. The browser blocks the request because of the **400**. Only an unknown origin gets no allow-origin header, and the tests check exactly that.
- No bugs turned up in the Day 8 application code.

### Compared with the Day 8 tests

| | Day 8 | Day 9 |
|---|---|---|
| Database | the development database; rows deleted at the end (left behind if a test crashed) | `…_test`, migrated automatically; transaction rollback |
| Users | registered through the API, one Argon2 hash each | saved by a factory with a hash computed once |
| Tokens | logged in through the API | signed directly by `auth_headers`; login is tested on its own |
| Cases | loops inside tests | `parametrize` with ids: each case reported on its own |
| Without PostgreSQL | nothing runs | 86 tests run |
| Size / time | 60 tests, ~5 s | 157 tests, 3.5 s |

## Notes

### 1. pytest fundamentals

- **Discovery:** pytest looks in `testpaths = ["tests"]` for files named `test_*.py`, then for functions named `test_*` (and classes named `Test*`). Folders don't need `__init__.py`. With `--import-mode=importlib`, two test files may even share a name.
- **Plain `assert`:** pytest rewrites asserts to show both sides on failure (`assert 1 == 2` with the values), so there is no `assertEqual`.
- **Exceptions:** `with pytest.raises(UserNotFound) as error:`, then check `error.value.reason`. `match=` checks the message, e.g. `match="uq_users_email"`.
- **Useful options:** `-q`/`-v`, `-x` (stop at the first failure), `-k rbac` (by name), `-m "not db"` (by marker), `--lf` (last failed), `--durations=5`, `-s` (show prints).
- **Markers:** `--strict-markers` turns a misspelled marker into an error instead of a silently ignored one. The `db` marker is declared in `pyproject.toml` and added by a hook. Built-in markers: `parametrize`, `skip`/`skipif`, `xfail` (expected to fail; `strict=True` fails when it starts passing).
- **Configuration** lives in `[tool.pytest.ini_options]`: `pythonpath`, `testpaths`, `addopts`, `markers`.

### 2. Test structure

- **Arrange, act, assert:** build the data (fixtures), do one thing, check the result. When a test needs several acts, it is usually several tests.
- **Name tests as sentences about behaviour**, e.g. `test_project_owner_cant_be_deleted`, not `test_delete_2`. The name is what you read in a failure report.
- **Mirror the code:** `tests/services/test_user_service.py` tests `app/services/user.py`.
- **Shared code:** fixtures go in `conftest.py`; plain functions and constants go in `tests/helpers.py`. Tests don't import from `conftest.py`, because pytest loads it in a special way.

### 3. Fixtures and scopes

A fixture is a function that a test asks for by naming it as a parameter. pytest builds it, passes it in, and runs the code after `yield` as teardown, **even when the test fails**.

| Scope | Built | Used here for |
|-------|-------|---------------|
| `function` (default) | for every test | `db`, `client`, users: anything a test may change |
| `module` / `package` | once per file / folder | (not needed) |
| `session` | once per run | `database` (create + migrate), `password_hash` (Argon2 once) |

- **Composition:** fixtures use other fixtures, e.g. `admin` → `make_user` → `db` → `database`. pytest builds each one once per test and shares it, so `member` and `admin` live in the same `db` transaction.
- **Factories:** `make_user(**fields)` and `auth_headers(user)` return functions, so a test can make as many objects as it needs, with the fields it cares about.
- **Overriding per folder:** `tests/services/conftest.py` defines `make_user`, `member` and `admin` again. In that folder they are plain objects in the fake repository; everywhere else they are rows. Tests look the same in both places.
- **A wider scope can't use a narrower one:** a session fixture can't request `db`. Session fixtures must also not hold state that tests change.
- **No `autouse`:** an automatic fixture would open a database connection for unit tests that don't need one. Each test asks for what it uses.

### 4. Parametrization

- `@pytest.mark.parametrize("args", [...])` runs one test per case, and each case is reported separately. Unlike a loop, one failing case doesn't hide the others.
- **Readable ids:** `pytest.param(..., id="register: short password")`, `ids=["method", "header"]`, or an `ids=` function (`InvalidToken-401`). The id shows in `-v` output and can be selected with `-k`.
- **Stacked decorators** multiply: in `test_account_routes`, 6 (role, target) rows × 3 methods give 18 cases.
- **Fixtures by name:** `request.getfixturevalue("admin")` picks a fixture from a parameter string, because parameters are fixed at collection time and fixtures are built per test.
- **Lazy values:** tokens in `BAD_TOKENS` are built by lambdas inside the test, so they depend on the test's user and are fresh when used.

### 5. Mocking and monkeypatching

| Tool | What it is | Used for |
|------|-----------|----------|
| **Fake** (`FakeUserRepository`) | a small working version (a dict) | data: tests check *results* ("the user is gone") |
| **`Mock(spec=Session)`** | records calls; `spec` refuses methods `Session` doesn't have | side effects: "`commit` was not called" |
| **`create_autospec(UserService, instance=True)`** | like `spec`, and also checks argument signatures | the services behind the HTTP layer |
| **`monkeypatch.setattr`** | swaps an attribute for one test, undone automatically | `verify_password`, `owns_projects`, `check_database`, `SessionLocal` |
| **`monkeypatch.setenv` / `delenv`** | environment variables for one test | settings tests |
| **`app.dependency_overrides`** | FastAPI's own replacement for a dependency | `get_db`, services, current user, settings |

- **Patch where the name is looked up**, not where it is defined. `AuthService` uses `verify_password` imported into `app.services.auth`, so the patch target is `"app.services.auth.verify_password"`. Patching `app.core.security.verify_password` would change nothing.
- **Mock at the edges, not the thing under test.** The service tests mock the session and repository, never the service. The repository tests mock nothing.
- **Too many mocks make tests brittle:** they pin *how* the code works, not *what* it does. Assert on mock calls only when the call is the behaviour, like "commit only on success" or "the dummy hash is checked".

### 6. Dependency overrides

`app.dependency_overrides[original] = replacement` makes every route use the replacement, *including in place of everything the original depended on*. Overriding `get_user_service` means no session and no database connection are created.

| Override | Where | Why |
|----------|-------|-----|
| `get_db` → rolled-back test session | `client` | real routes, real SQL, isolated test |
| `get_user_service` / `get_auth_service` → autospec mocks | `offline_client` | test the HTTP layer alone: validation, status codes, headers |
| `get_current_user` → fixed admin | `offline_client` | skip JWT where it isn't what is tested |
| `get_settings` → copy with a 5-minute lifetime | `test_token_lifetime_comes_from_the_settings` | test configuration without touching the environment |

The overrides are global to `app`, so the fixtures clear them after `yield`. This runs even if the test fails, so no test leaks a mock into the next one.

### 7. Testing services and repositories separately

- **Services** contain rules, so their tests are *unit* tests: a fake repository, a mock session, and `pytest.raises` for each rule. They run in milliseconds and pinpoint the failing rule.
- **Repositories** contain SQL, so their tests need the *real* database. A fake can't tell you that `exists()` is written correctly, that `uuidv7()` fills the id, that the unique constraint is named `uq_users_email`, or that `ON DELETE CASCADE` removes memberships.
- **Why not SQLite for speed?** It has no `uuidv7()`, no PostgreSQL enums and different constraint behaviour, so tests could pass against a database that production doesn't use. A local PostgreSQL with rollback is already fast: all 71 database tests take 2.6 s.
- **The repository test proves the layer contract:** `add` + `flush` + `rollback` leaves nothing behind, so the repository never commits. The service decides that.

### 8. Test database and transaction isolation

| Strategy | Speed | Isolation | Catch |
|----------|-------|-----------|-------|
| **Rollback per test (used here)** | fastest | full, even when a test crashes | code that opens its own session (`SessionLocal`) bypasses it and must be patched (`test_make_admin.py`) |
| Truncate tables after each test | slower | full | must list every table; leftovers if teardown is skipped |
| Recreate the database per run | slow start | between runs only | tests inside a run still share data |
| Delete created rows (Day 8) | medium | fragile | rows left behind when a test crashes before cleanup |

Pitfalls met here:

- The shared session's cache: fixed with `expire_all()` before each request (see "Found while writing the tests").
- `now()` is the same for every row in the transaction.
- A failed flush leaves the session unusable until `rollback()`. The `get_db` override always rolls back, and repository tests that expect an `IntegrityError` call `db.rollback()` themselves.

For parallel runs (`pytest-xdist`), give each worker its own database (`…_test_gw0`, `…_test_gw1`). Tests that insert the same unique values (`"P-1"`) would otherwise wait on each other's locks.

### 9. Testing authentication and authorization

- **Tokens without logging in.** `auth_headers(user)` signs a real token with the app's key. Login is tested in its own tests, and the other tests don't pay for an Argon2 check each time.
- **Bad tokens at two levels.** `core/test_security.py` checks *why* each token is refused (`ExpiredSignatureError`, `InvalidAlgorithmError`…, the reason that goes to the audit log). `api/test_auth.py` checks that the client always gets the same 401 with `WWW-Authenticate: Bearer`.
- **Authorization as a table.** The RBAC matrix states the whole policy in one place: role × target × method → status. A missing id is 403 for a member, not 404, so ids can't be probed. A new route or rule is one more row.
- **Trust nothing from the client.** A `role: admin` claim inside the token is ignored, `role` in a register or update body is a 422, and a role change applies to tokens already issued, because the role is read from the database on each request.

### 10. Testing validation and error responses

- **Validation** is tested on the HTTP layer alone (`offline_client`). Each case checks the status, the exact `loc` and `type`, that no `input` is echoed, and that **no service method was called** (`method_calls == []`). That last check proves validation happens before any business logic.
- **Custom exceptions** are tested by making the mocked service raise each one. Status code, body and the `WWW-Authenticate` header come from `app/api/errors.py` alone.
- **`test_every_error_class_has_a_status_code`** walks all `AppError` subclasses. If someone adds an error without a kind, it would quietly become a 400; the test fails instead.
- **Safety nets get tests too:** an `IntegrityError` becomes a generic 409 (with the mock, and with a real database constraint in `test_exposure.py`), and an unexpected exception becomes a plain 500 that doesn't leak the message.

### 11. Integration vs unit tests

```text
            ▲ fewer, slower, more realistic
  Newman    │  a running server (Day 8 collection, unchanged)
  API + DB  │  58 tests: routes → services → SQL → PostgreSQL
  Repo + DB │  13 tests: SQL, migrations and the CLI against PostgreSQL
  Unit      │  86 tests: core, services, HTTP layer with mocks, structure — no database
            ▼ many, fast, precise
```

- **Unit tests** say *which* rule broke and run without infrastructure.
- **Integration tests** prove the parts fit together: dependency wiring, SQL, constraints, migrations.
- You need both. The `memberships` probe was caught only by the database tests, while a broken rule is reported most clearly by the service tests.

`-m "not db"` is the quick loop while editing; the full run goes before every commit (and in CI).

### 12. Regression testing

When a bug is found, first write a test that fails because of it, then fix it. The test stays, so the bug can't come back unnoticed.

- `test_deleting_a_project_member_removes_their_memberships`: the Day 6 bug (deleting a project member returned 500).
- `test_validation_errors_dont_echo_the_password`: the Day 7 decision to strip `input` from 422s.
- `test_migrations_match_the_models`: models and migrations drifting apart.
- `test_listing_users_runs_a_fixed_number_of_queries`: performance regressions (N+1).

The probe table above is a hand-made form of *mutation testing*: break the code and see whether a test notices. Tools like `mutmut` automate it.

### 13. External services without network calls

This API calls no external services. If it sent e-mails or called a payment API, the tests would never make real network calls: those are slow, flaky, cost money and have side effects. The same layers apply:

```python
# The service receives a client (constructor injection), like the repository.
class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, subject: str) -> None:
        self.sent.append((to, subject))


app.dependency_overrides[get_mailer] = lambda: fake_mailer  # API tests


# The real client is tested against a fake transport, not the internet.
def handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"id": "msg_1"})


client = httpx.Client(transport=httpx.MockTransport(handler))
```

- **Service tests:** pass a fake (as with `FakeUserRepository`).
- **API tests:** override the dependency that builds the client.
- **The real client's code:** test it with `httpx.MockTransport` (or `respx`). Check timeouts and error responses too, not only the happy path.
- **The real service itself:** check it in a separate, clearly marked contract test, run on purpose and never as part of the normal suite.

### 14. Detecting N+1 queries

An N+1 is one query for the list plus one more query *per row*, usually from a lazy relationship touched in a loop or a response model. With 20 rows it is invisible; with 2,000 it is a slow endpoint.

`test_queries.py` listens to SQLAlchemy's `before_cursor_execute` event and counts SELECTs for the same request with 1 user and with 20. The count must be the same (2: the current user, then the page):

```python
event.listen(engine, "before_cursor_execute", record)
try:
    send_request()
finally:
    event.remove(engine, "before_cursor_execute", record)
```

The fix for a real N+1 is eager loading (`selectinload(User.projects)`) or a join in the repository, and this test then stays as the guard. Other ways to spot it: `echo=True` on the engine during development, or `lazy="raise"` on relationships so a lazy load becomes an error.

### 15. Coverage

- `pytest --cov` (pytest-cov / coverage.py) reports which lines and **branches** ran (`branch = true`): both sides of every `if`.
- Here it is 100%. `if __name__ == "__main__":` is excluded, because that is the CLI's argument handling, not logic.
- **Coverage shows what ran, not what was checked.** A test without asserts gives coverage too. Treat it as a map of *untested* code, not a score to maximise.
- `fail_under = 95` stops coverage from silently dropping. It is below 100 so that a small, deliberate gap doesn't block work.
- The only lines missing before the last test were the real `get_db`, because every API test overrides it. Instead of a test just for coverage, `test_the_real_session_dependency_works` sends one read-only request through the real dependency, which also proves the production wiring.

### 16. Flaky tests

A flaky test passes and fails on the same code. People then stop trusting failures. The usual causes, and how this suite avoids them:

| Cause | Here |
|-------|------|
| Order dependence / shared state | rollback per test; overrides cleared in teardown; checked with 3 random orders |
| Time | no `sleep`; expired tokens use a fixed past `exp` (`0` or `now - 1 s`); `created_at` set explicitly where order matters |
| Undefined ordering | the repository orders by `created_at`; the tests make it unambiguous |
| Unique values colliding | `uuid4()` in emails; fixed values like `"P-1"` only inside a rolled-back transaction |
| Network / external services | none (note 13) |
| Leftover data from earlier runs | rollback; checked that 0 rows remain |
| Caches between requests | `expire_all()` per request |

When a test is flaky, fix it or delete it. Retrying it until it passes (`pytest-rerunfailures`) hides a real race.

### 17. Writing maintainable tests

- **Test behaviour through the public interface** (HTTP, service methods), not private details. `_require_admin` is never called directly.
- **One reason to fail per test**, and a name that says which behaviour broke.
- **No logic in tests** beyond simple lookups. If a test needs an `if`, it is probably two tests or a parameter.
- **Build data with factories,** overriding only the fields that matter to the test (`make_user(deleted_at=…)`). Unrelated defaults stay hidden.
- **Keep it fast:** expensive work once per session (`password_hash`, migrations), cheap work per test. The whole suite runs in seconds, so it gets run.
- **Don't duplicate:** each rule is checked in detail once, at the lowest level that can see it, plus one end-to-end check that it is wired up.

### 18. What to mock, and what should use the real database

| Part | Unit tests | API / integration tests | Why |
|------|-----------|--------------------------|-----|
| SQL, constraints, defaults, cascades | fake repository | **real** PostgreSQL test DB | only the real database proves SQL and constraints |
| Session `commit` / `refresh` | `Mock(spec=Session)` | real (inside the rolled-back transaction) | "no commit on failure" is a rule worth asserting |
| Password hashing | real (hashed once per run) | real | it is the security contract; just slow, so done once |
| JWT signing / checking | real | real (fixture signs directly) | cheap and pure |
| Current user | object passed in | real token; overridden only in `offline_client` | auth is tested where it matters, skipped where it doesn't |
| Services | real | real; mocked only for HTTP-layer tests | |
| Settings | `Settings(_env_file=None, …)` | `get_settings` override | no dependence on the developer's `.env` |
| Time | fixed timestamps | fixed timestamps | no `sleep`, no flakiness |
| External HTTP (if any) | fake | fake via dependency override | never the network |

## Resources

Assignment material:

- [pytest documentation](https://docs.pytest.org/en/stable/): [getting started](https://docs.pytest.org/en/stable/getting-started.html), [how to invoke pytest](https://docs.pytest.org/en/stable/how-to/usage.html), [markers](https://docs.pytest.org/en/stable/how-to/mark.html), [parametrize](https://docs.pytest.org/en/stable/how-to/parametrize.html), [good practices (layout, import modes)](https://docs.pytest.org/en/stable/explanation/goodpractices.html)
- [pytest: How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html) and [About fixtures](https://docs.pytest.org/en/stable/explanation/fixtures.html)
- [pytest: How to monkeypatch/mock modules and environments](https://docs.pytest.org/en/stable/how-to/monkeypatch.html)
- [FastAPI: Testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [FastAPI: Testing Dependencies with Overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [SQLAlchemy: Transactions and Connection Management](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html), especially [Joining a Session into an External Transaction (such as for test suites)](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html#joining-a-session-into-an-external-transaction-such-as-for-test-suites)
- [Real Python: Effective Python Testing With pytest](https://realpython.com/pytest-python-testing/)
- ArjanCodes on YouTube: [pytest fixtures videos](https://www.youtube.com/@ArjanCodes/search?query=pytest%20fixtures)

Also read:

- [FastAPI: Testing Events (lifespan)](https://fastapi.tiangolo.com/advanced/testing-events/)
- [pytest: Flaky tests](https://docs.pytest.org/en/stable/explanation/flaky.html)
- [unittest.mock](https://docs.python.org/3/library/unittest.mock.html) (`Mock`, `spec`, `create_autospec`)
- [pytest-cov](https://pytest-cov.readthedocs.io/) and [coverage.py: branch coverage](https://coverage.readthedocs.io/en/latest/branch.html)
- [SQLAlchemy: Core events (`before_cursor_execute`)](https://docs.sqlalchemy.org/en/20/core/events.html#sqlalchemy.events.ConnectionEvents.before_cursor_execute)
- [HTTPX: Transports / MockTransport](https://www.python-httpx.org/advanced/transports/)
- [pytest-randomly](https://github.com/pytest-dev/pytest-randomly)

None of these are published as PDFs, so there is no `docs/` folder this day.
