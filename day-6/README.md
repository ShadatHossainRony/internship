# Day 6: FastAPI Fundamentals

A User CRUD API built with FastAPI, Pydantic v2 and the task tracker SQLAlchemy models. It runs on the `task_tracker_alembic` database from Day 5.

## Setup

Requirements:

- The PostgreSQL container from Day 3 is running.
- The Day 5 migrations are applied: `cd day-5 && uv run alembic upgrade head`.

```bash
cd day-6
uv sync
uv run fastapi dev app/main.py     # http://127.0.0.1:8000, reloads on code changes
uv run pytest -q                   # automated tests
uv run ruff check . && uv run ruff format --check .
npx newman run postman/user-api.postman_collection.json   # every endpoint, while the server runs
```

Interactive docs: http://127.0.0.1:8000/docs (Swagger UI) and http://127.0.0.1:8000/redoc.

Settings can be overridden with environment variables or a `.env` file (see `.env.example`).

## Structure

| File | Contents |
|------|----------|
| `app/main.py` | the `FastAPI` app, router registration, middleware, exception handler, `/health` |
| `app/config.py` | `Settings` (pydantic-settings) and the cached `get_settings` dependency |
| `app/database.py` | engine, `SessionLocal`, the `get_db` session dependency |
| `app/models.py` | SQLAlchemy models, copied from Day 5 (Day 4 models + unique email + username), with the membership delete fix |
| `app/schemas.py` | Pydantic v2 schemas: `UserCreate`, `UserUpdate`, `UserRead` |
| `app/routers/users.py` | `APIRouter` with the five User routes |
| `tests/test_users.py` | pytest tests with `TestClient` |
| `postman/user-api.postman_collection.json` | Postman collection: valid and invalid requests for every endpoint |
| `.env.example` | example settings file |

## Endpoints

| Method | Path | Body | Success | Errors |
|--------|------|------|---------|--------|
| GET | `/health` | | 200 | |
| POST | `/users` | `UserCreate` | 201 + user | 409 email taken (in any letter case), 422 invalid body |
| GET | `/users?skip=0&limit=20` | | 200 + list | 422 invalid `skip`/`limit` |
| GET | `/users/{user_id}` | | 200 + user | 404 not found, 422 invalid UUID |
| PATCH | `/users/{user_id}` | `UserUpdate` | 200 + user | 404, 409, 422 |
| DELETE | `/users/{user_id}` | | 204, no body | 404, 409 the user still owns projects, tasks or comments |

## Notes

### 1. What FastAPI is

- A Python framework for building APIs. It is built on two libraries:
  - **Starlette**: the web part (routing, requests, responses, middleware, WebSockets).
  - **Pydantic**: the data part (validation, conversion, serialization).
- It uses standard Python **type hints**. One declaration gives request validation, type conversion, editor autocompletion and API docs.
- It is an **ASGI** application. ASGI is the async successor of WSGI (used by Flask and classic Django), so a single process can handle many requests while it waits on I/O.
- **Uvicorn** is the ASGI server that runs the app.
- Docs are generated automatically from the code, following the **OpenAPI** standard:
  - `/docs`: Swagger UI, where every endpoint can be called from the browser
  - `/redoc`: ReDoc, read-only documentation
  - `/openapi.json`: the raw schema, which other tools such as Postman can import

### 2. Installing and running

```bash
uv add "fastapi[standard]"   # FastAPI + uvicorn, the fastapi CLI, httpx, email-validator, python-multipart, jinja2
```

```python
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def root():
    return {"message": "Hello"}
```

| Command | Use |
|---------|-----|
| `fastapi dev app/main.py` | development: auto-reload, listens on 127.0.0.1:8000 |
| `fastapi run app/main.py` | production: no reload, listens on 0.0.0.0:8000 |
| `uvicorn app.main:app --reload` | the same thing, calling Uvicorn directly |

### 3. Path operations

- **Path**: the URL part after the domain, e.g. `/users/42`.
- **Operation**: the HTTP method.
- `@app.get("/users")` is a *path operation decorator*; the function under it is the *path operation function*.

| Method | Meaning | Typical success code |
|--------|---------|----------------------|
| GET | read | 200 |
| POST | create | 201 |
| PUT | replace the whole resource | 200 |
| PATCH | change some fields | 200 |
| DELETE | delete | 204 |

A path operation can return a `dict`, a `list`, a Pydantic model, or an ORM object together with `response_model`. FastAPI converts the result to JSON.

### 4. Path parameters

```python
@app.get("/users/{user_id}")
def get_user(user_id: uuid.UUID): ...
```

- The type hint converts and validates the value. `/users/abc` returns **422** without running the function.
- Routes are matched **in order**. Declare `/users/me` before `/users/{user_id}`, otherwise `me` is read as a user id.
- Use an `Enum` type to allow only fixed values.
- `Path()` adds validation: `user_id: Annotated[int, Path(ge=1)]`.

### 5. Query parameters

Function parameters that are not part of the path become query parameters: `/users?skip=0&limit=20`.

```python
def list_users(
    skip: Annotated[int, Query(ge=0)] = 0,  # optional, has a default
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    search: str | None = None,  # optional, may be missing
    tag: Annotated[list[str] | None, Query()] = None,  # ?tag=a&tag=b
): ...
```

- No default means the parameter is **required**.
- `bool` accepts `1`, `true`, `on`, `yes` as true and `0`, `false`, `off`, `no` as false (any letter case). Anything else gives 422.
- `Query()` validation: `min_length`, `max_length`, `pattern`, `ge`, `gt`, `le`, `lt`, plus `alias` and `description`.

### 6. Request body

A parameter typed with a Pydantic model is read from the JSON body.

How FastAPI decides where each parameter comes from:

| Parameter | Source |
|-----------|--------|
| name appears in the path | path |
| simple type (`int`, `str`, `bool`, `UUID`, ...) | query |
| Pydantic model | body |
| `Annotated[..., Body()]` | body (for a single value) |
| `Annotated[..., Header()]` / `Cookie()` / `Form()` / `File()` | header, cookie, form, file |

### 7. Pydantic v2

A `BaseModel` declares fields with types. Creating an instance validates and converts the data, or raises `ValidationError` with all errors at once.

```python
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: EmailStr  # needs the email-validator package
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-z0-9_]+$")
    age: int | None = Field(default=None, ge=0)

    @field_validator("username")
    @classmethod
    def not_reserved(cls, value: str) -> str:
        if value in {"admin", "root"}:
            raise ValueError("username is reserved")
        return value
```

- **Lax mode (default)** converts compatible input: `"5"` becomes `5` for an `int` field. Strict mode (`Field(strict=True)` or `ConfigDict(strict=True)`) does not.
- Useful types: `EmailStr`, `uuid.UUID`, `datetime`, `HttpUrl`, `Literal["a", "b"]`, `Enum`.
- `@model_validator(mode="after")` checks several fields together (e.g. `end_date > start_date`).
- Validator modes: `"after"` (default, gets the converted value), `"before"` (gets the raw input), `"wrap"`, and `"plain"` (field validators only).
- A validator can also be attached to a type with `Annotated`, so it is reusable. This project stores emails in lowercase this way:

  ```python
  Email = Annotated[EmailStr, AfterValidator(str.lower)]
  ```

- `EmailStr` lowercases only the domain (`Alice@Example.COM` → `Alice@example.com`), so the full lowercase is done by the validator above.

| Method | Purpose |
|--------|---------|
| `model.model_dump()` | to a `dict` |
| `model.model_dump(exclude_unset=True)` | only the fields the client actually sent |
| `model.model_dump_json()` | to a JSON string |
| `Model.model_validate(data)` | from a `dict` (or an object, with `from_attributes`) |
| `Model.model_validate_json(text)` | from a JSON string |
| `model.model_copy(update={...})` | copy with changes (the changes are **not** validated) |
| `Model.model_json_schema()` | JSON Schema |

**v1 vs v2.** Many tutorials still use v1 syntax. This project pins `pydantic>=2.13,<3`.

| v1 (legacy) | v2 |
|-------------|----|
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` |
| `.dict()` / `.json()` | `.model_dump()` / `.model_dump_json()` |
| `parse_obj()` / `parse_raw()` / `from_orm()` | `model_validate()` / `model_validate_json()` / `model_validate()` with `from_attributes=True` |
| `@validator` / `@root_validator` | `@field_validator` / `@model_validator` |
| `Field(regex=...)` | `Field(pattern=...)` |
| `.copy(update=...)` / `.schema()` | `.model_copy(update=...)` / `.model_json_schema()` |
| `from pydantic import BaseSettings` | `from pydantic_settings import BaseSettings` (separate package) |
| `Optional[X]` field defaults to `None` | `X \| None` is still **required** unless a default is given |

### 8. Separate schemas for input and output

| Schema | Used for | Contains |
|--------|----------|----------|
| `UserCreate` | POST body | fields the client provides |
| `UserUpdate` | PATCH body | the same fields, all optional |
| `UserRead` | responses | stored fields, including `id`, `created_at`, `updated_at` |

- The client must not set `id` or `created_at`, so they are not in `UserCreate`. Fields a schema doesn't declare are ignored by default (`extra="ignore"`); `ConfigDict(extra="forbid")` turns them into a 422.
- `response_model=UserRead` **filters** the output. Only the declared fields are sent, so internal columns such as a password hash or `deleted_at` never leak.
- `ConfigDict(from_attributes=True)` lets `UserRead` read a SQLAlchemy object's attributes.
- The return type annotation can be used instead of `response_model`. When both are given, `response_model` wins.

### 9. Status codes

```python
@router.post("", status_code=status.HTTP_201_CREATED)
```

| Code | Meaning |
|------|---------|
| 200 OK | success with a body |
| 201 Created | resource created |
| 204 No Content | success, empty body (must not return one) |
| 400 Bad Request | request is wrong in a way validation cannot express |
| 401 Unauthorized | not logged in |
| 403 Forbidden | logged in, not allowed |
| 404 Not Found | resource does not exist |
| 409 Conflict | conflicts with current state (duplicate email) |
| 422 Unprocessable Content | request validation failed |
| 500 Internal Server Error | unhandled exception |

### 10. Validation errors (422)

When the path, query or body does not match the declared types, FastAPI returns **422** without calling the function. All errors are listed together. Actual response from this API for `{"email": "not-an-email", "username": "b"}`:

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "email"],
      "msg": "value is not a valid email address: An email address must have an @-sign.",
      "input": "not-an-email",
      "ctx": {"reason": "An email address must have an @-sign."}
    },
    {
      "type": "string_too_short",
      "loc": ["body", "username"],
      "msg": "String should have at least 3 characters",
      "input": "b",
      "ctx": {"min_length": 3}
    },
    {
      "type": "missing",
      "loc": ["body", "full_name"],
      "msg": "Field required",
      "input": {"email": "not-an-email", "username": "b"}
    }
  ]
}
```

- `loc`: where the error is (`body`, `query`, `path`, `header`) and which field.
- `type`: machine-readable error code; `msg`: human-readable message.
- A body sent without `Content-Type: application/json` is not read as JSON, so it also gets a 422 (`model_attributes_type`).

### 11. Exception handling

**`HTTPException`** stops the request and returns an error response. It must be **raised**, not returned:

```python
raise HTTPException(status_code=404, detail="User not found")
# -> 404 {"detail": "User not found"}
```

**Custom exception handlers** turn any exception type into a response, in one place:

```python
@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "Email already registered"})
```

- The default handlers can be replaced by registering a handler for `RequestValidationError` (422) or `starlette.exceptions.HTTPException`. The defaults remain importable from `fastapi.exception_handlers`, so a custom handler can log the error and then call them.
- An exception with no handler becomes **500 Internal Server Error**, and the traceback goes to the server log only.
- Do not send raw database errors to clients: they expose table and constraint names.

### 12. Dependency injection

A path operation declares what it needs, and FastAPI creates and passes it. This is used for code shared by many routes: database sessions, settings, the current user, pagination.

```python
def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session  # code after yield runs when the request is finished


SessionDep = Annotated[Session, Depends(get_db)]  # reusable type alias


def get_user_or_404(user_id: uuid.UUID, db: SessionDep) -> User:  # a dependency using a dependency
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    return user


@router.get("/{user_id}")
def get_user(user: Annotated[User, Depends(get_user_or_404)]): ...
```

- A dependency is any callable (function or class). Its own parameters are resolved the same way: path, query, body or other dependencies. This forms a **dependency tree**.
- **Per-request cache:** if the same dependency appears several times in one request, it is called **once**. In `update_user`, the route and `get_user_or_404` get the **same** session. Use `Depends(dep, use_cache=False)` to turn this off.
- **Dependencies with `yield`:** the code before `yield` is setup, the code after is cleanup (closing the session). If the dependency catches an exception, it must re-raise it.
  - By default the cleanup runs **after the response is sent** (`scope="request"`). `Depends(dep, scope="function")` runs it when the route returns, before the response.
  - If the route raises, the exception passes through the dependency first (the `with` block closes the session and rolls back), then reaches the exception handler. Checked with this project's 409 handler.
- **Dependencies without a value:** `dependencies=[Depends(verify_token)]` on a path operation, on an `APIRouter`, or on `FastAPI(...)` for every route.
- **Testing:** `app.dependency_overrides[get_db] = get_test_db` replaces a dependency without changing the routes.

### 13. Routers

`APIRouter` splits routes into modules, the way a large Flask app uses blueprints:

```python
# app/routers/users.py
router = APIRouter(prefix="/users", tags=["users"])


@router.get("")  # -> GET /users
def list_users(): ...


# app/main.py
app.include_router(users.router)
```

- `prefix` is added to every path and must not end with `/`. `tags` groups the routes in `/docs`.
- A router can also have `dependencies=[...]` (e.g. authentication for every route in it) and `responses={...}`.
- With `prefix="/users"`, `@router.get("/")` gives `/users/`, and a request to `/users` gets a 307 redirect. `@router.get("")` gives `/users` directly.

### 14. Settings and environment variables

Configuration changes between environments (local, CI, production), and secrets must not be in the code. `pydantic-settings` reads them from the environment, with types and validation:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    app_name: str = "User API"
    database_url: str = "postgresql+psycopg://..."
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

- Each field is read from the environment variable with the same name, case-insensitive (`DATABASE_URL` → `database_url`).
- Priority, highest first: arguments passed to `Settings(...)` → environment variables → `.env` file → defaults.
- Values are converted and validated. A list or dict comes from JSON: `CORS_ORIGINS=["http://a.com","http://b.com"]`.
- `@lru_cache` reads the environment and the `.env` file once, not on every request.
- `Depends(get_settings)` in a route (see `/health`) lets tests replace the settings with `app.dependency_overrides[get_settings]`.
- Commit `.env.example`, never `.env`. `.env` is in `.gitignore`.

### 15. Middleware

Middleware runs for **every** request before the route, and for every response after it:

```
client → middleware (before) → route → middleware (after) → client
```

```python
@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)  # runs the rest of the app
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response
```

- Class-based middleware is added with `app.add_middleware(Class, **options)`.
- **Order:** the middleware added last is the outermost, so it sees the request first and the response last.
- Built-in middleware: `CORSMiddleware`, `GZipMiddleware` (compresses responses), `TrustedHostMiddleware` (checks the `Host` header), `HTTPSRedirectMiddleware`.
- Middleware is for things every request needs (headers, timing, logging, CORS). Dependencies are for things specific routes need.

**CORS (Cross-Origin Resource Sharing):** a browser blocks a page on one origin (scheme + host + port, e.g. `http://localhost:5173`) from reading responses from another origin (`http://localhost:8000`), unless the API allows it:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # exact origins of the frontend
    allow_methods=["*"],
    allow_headers=["*"],
)
```

- CORS is enforced only by browsers. Postman and curl ignore it.
- Defaults are strict: `allow_origins=[]`, `allow_methods=["GET"]`, `allow_headers=[]` (simple headers such as `Content-Type` are always allowed), `allow_credentials=False`.
- A preflight (`OPTIONS`) from an origin that isn't listed gets **400** and no `Access-Control-Allow-Origin` header.
- With `allow_credentials=True` (cookies), `allow_origins`, `allow_methods` and `allow_headers` cannot be `["*"]`.

### 16. `def` vs `async def`

| Route type | Runs in | Use when |
|------------|---------|----------|
| `async def` | the event loop | everything inside is awaited and non-blocking (async DB driver, `httpx.AsyncClient`) |
| `def` | a thread pool | the code blocks: sync SQLAlchemy, `requests`, file I/O |

A blocking call inside `async def` (e.g. `time.sleep()` or a sync database query) stops the whole server until it finishes. This project uses sync SQLAlchemy, so the routes are plain `def`.

### 17. Database session per request

```
request → get_db opens a Session → route: add / change / delete → commit → refresh → response → session closed
```

- One session per request, created by the `get_db` dependency and always closed by its `with` block.
- `commit()` is called explicitly in each route that writes. If the route raises, the session is closed without a commit, which rolls back the transaction.
- `refresh(user)` after `commit()` loads values set by the database (`id`, `created_at`, `updated_at`).
- PATCH applies only the fields that have a value: `payload.model_dump(exclude_none=True)`. A field sent as `null` is skipped too. `exclude_unset=True` would keep a sent `null` and try to store it, but every column here is `NOT NULL`.
- **Deletes and foreign keys:** the database decides what happens to rows that point at the user.
  - `project_members.user_id` is `ON DELETE CASCADE`. The ORM relationship needs `cascade="all, delete-orphan", passive_deletes=True` so the database can delete the memberships. Without it SQLAlchemy tries to set `user_id` (part of the primary key) to NULL and the request fails with **500**.
  - A user who still owns projects, reported tasks or comments can't be deleted: the database refuses, and the `IntegrityError` handler answers **409**.
- The engine is created **once** at import time. Creating an engine per request would create a new connection pool every time.

### 18. Automated testing

```python
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_get_missing_user_returns_404():
    assert client.get(f"/users/{uuid.uuid4()}").status_code == 404
```

- `TestClient` (built on httpx) calls the app in-process; no server needs to run.
- Test failures as well as successes: 404, 409, 422 and the error body.
- `app.dependency_overrides` swaps the database or settings for tests. Reset it with `app.dependency_overrides = {}`.
- `with TestClient(app) as client:` also runs the app's startup and shutdown (lifespan). This app has none, so a plain `TestClient(app)` is enough.

### 19. Manual API testing tools

These test the API on its own, before a frontend exists. They show the raw status code, headers and body.

| Tool | Notes |
|------|-------|
| Swagger UI (`/docs`) | built in; "Try it out" on each endpoint |
| **Postman** | desktop app: requests, collections, variables, test scripts, Collection Runner |
| **Thunder Client** | VS Code extension with similar features (collections, environments, tests) |
| curl / HTTPie | command line, easy to put in scripts and docs |

Postman concepts:

- **Collection**: a saved group of requests. It can be exported and imported as JSON (`postman/` in this folder).
- **Variables**: `{{baseUrl}}` and `{{userId}}` are replaced when a request is sent. They are set per collection or per environment (local, staging).
- **Pre-request script**: JavaScript that runs before a request, e.g. `pm.collectionVariables.set("email", ...)`.
- **Tests** (post-response script): JavaScript that runs after a response:

  ```js
  pm.test("Status is 201", () => pm.response.to.have.status(201));
  pm.collectionVariables.set("userId", pm.response.json().id);
  ```

- **Collection Runner**: runs every request in order and reports passed and failed tests. **Newman** is its command-line version, used in CI.

What to check for every endpoint:

1. Status code for valid input (200, 201, 204).
2. Status code and error body for invalid input (404, 409, 422).
3. Response body shape: fields, types, and nothing extra leaked.
4. **Persistence**: after POST, PATCH or DELETE, a GET returns the new state.

### 20. Common mistakes

| Mistake | Result | Do instead |
|---------|--------|------------|
| One schema for input and output | clients can set `id`; internal fields leak | `Create` / `Update` / `Read` schemas |
| Returning an ORM object without `response_model` | error or leaked columns | `response_model=UserRead` + `from_attributes=True` |
| Pydantic v1 syntax (`orm_mode`, `.dict()`) | deprecation warnings or errors on v2 | v2 names (table in section 7) |
| Blocking code in `async def` | the whole server stalls | plain `def`, or async libraries |
| `return HTTPException(...)` | returned as a 200 body | `raise HTTPException(...)` |
| Engine or settings created per request | slow; new pool each time | create once, `@lru_cache` |
| Forgetting `commit()` | change silently discarded when the session closes | commit in write routes |
| Catching an exception in a `yield` dependency without re-raising | the error is hidden | re-raise it |
| `/users/{id}` declared before `/users/me` | `me` treated as an id | fixed paths first |
| Returning a body with 204 | invalid response | return `None` |
| Secrets in code or a committed `.env` | leaked credentials | environment variables, `.env.example` |
| Sending raw database errors to clients | exposes schema details | map them to a clean message (409) |
| `allow_origins=["*"]` with credentials | rejected by browsers | list exact origins |
| Relationship without `passive_deletes` on an `ON DELETE CASCADE` key | 500 on delete (SQLAlchemy blanks a primary key) | `cascade="all, delete-orphan", passive_deletes=True` |
| Emails compared with letter case | `Alice@x.com` and `alice@x.com` become two accounts | store emails in lowercase |

## Hands-on: testing every endpoint

Run against the real `task_tracker_alembic` database (PostgreSQL container from Day 3, Day 5 migrations at head).

| Check | Result |
|-------|--------|
| `uv run pytest -q` | 15 passed |
| Newman, Postman collection (`postman/`) | 22 requests, 34 assertions, 0 failed |
| `ruff check` / `ruff format --check` | clean |

The collection sends valid and invalid requests to every endpoint and checks:

- **Status codes:** 200, 201, 204 for valid input; 404, 409, 422 for invalid input.
- **Validation errors:** the 422 body names the wrong field (`loc`).
- **Persistence:** after POST the user is in the list and can be read; after PATCH a GET returns the new value; after DELETE a GET returns 404.

Checked by hand with curl:

- trailing slash: `/users/` → 307 to `/users`;
- CORS preflight: allowed origin → 200, other origin → 400;
- `id` / `created_at` sent in a POST body → ignored;
- `updated_at` changes on PATCH;
- deleting a project owner → 409, the user is kept.

Bugs found and fixed:

1. **Deleting a user who is a project member returned 500.** `User.memberships` had no `passive_deletes`, so SQLAlchemy tried to set `project_members.user_id` (part of the primary key) to NULL. Fixed in `app/models.py`. The Day 5 models have the same relationship.
2. **The same email could be registered twice in different letter case** (`Edge-A@Example.com` next to `edge-a@example.com`). Emails are now stored in lowercase (`app/schemas.py`).

## Resources

- [FastAPI Tutorial - User Guide](https://fastapi.tiangolo.com/tutorial/)
- [FastAPI: Dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/)
- [FastAPI: Settings and Environment Variables](https://fastapi.tiangolo.com/advanced/settings/)
- [FastAPI: Bigger Applications (routers)](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [FastAPI: Handling Errors](https://fastapi.tiangolo.com/tutorial/handling-errors/)
- [FastAPI: Middleware](https://fastapi.tiangolo.com/tutorial/middleware/) and [CORS](https://fastapi.tiangolo.com/tutorial/cors/)
- [FastAPI: Dependencies with yield](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)
- [FastAPI: SQL (Relational) Databases](https://fastapi.tiangolo.com/tutorial/sql-databases/)
- [FastAPI: Testing](https://fastapi.tiangolo.com/tutorial/testing/) and [Testing Dependencies with Overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/)
- [Pydantic: Settings Management](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- [Pydantic v2 Documentation](https://docs.pydantic.dev/latest/) and [Migration Guide](https://docs.pydantic.dev/latest/migration/)
- [Postman](https://www.postman.com/) / [Thunder Client](https://www.thunderclient.com/)
- Sarthaksavvy, ["FastAPI - A python framework | Full Course"](https://youtu.be/7t2alSnE2-I) (YouTube)
- ArjanCodes, "FastAPI Best Practices" (YouTube)
