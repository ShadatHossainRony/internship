# Day 12: Debugging, Docker, Deployment, CI/CD & GCS

The full stack from the last days, in containers: the FastAPI user API (Day 7, layered on Day 8, tested on Day 9), the Next.js admin frontend (Day 11) and PostgreSQL 18. Later steps add a Google Cloud Storage upload endpoint, a GitHub Actions workflow, and the debugging exercises.

The work is done step by step, and this README grows with it.

## Progress

| Step | What | Status |
| --- | --- | --- |
| 1 | Docker: two Dockerfiles, a Compose file with networks, a volume and secrets | done: stack healthy, Day 11 browser test 37 / 37 against the containers |
| 2 | Docker debugging: a container that keeps restarting, Cloud Run-style startup failures | next |
| 3 | GCS upload endpoint with signed URLs (local emulator first, real bucket at the end) | |
| 4 | GitHub Actions: ruff, tests and image builds on every pull request | |
| 5 | Debugging exercises: browser → API, slow endpoint and `EXPLAIN`, `git bisect`, intermittent timeout | |
| 6 | Root-cause investigation of a feature broken by someone else | |

## Contents

- [Run it with Docker](#run-it-with-docker)
- [Project structure](#project-structure)
- [What changed from Day 9 and Day 11](#what-changed-from-day-9-and-day-11)
- **Part 2: Docker**
  1. [Images and the two Dockerfiles](#1-images-and-the-two-dockerfiles)
  2. [The Compose file: four services](#2-the-compose-file-four-services)
  3. [Networks: who can reach whom](#3-networks-who-can-reach-whom)
  4. [The database volume](#4-the-database-volume)
  5. [Build arguments, environment variables and secrets](#5-build-arguments-environment-variables-and-secrets)
  6. [Health checks, start order and restarts](#6-health-checks-start-order-and-restarts)
  7. [Everyday commands](#7-everyday-commands)
- [Checks so far](#checks-so-far)

## Run it with Docker

Your user isn't in the `docker` group on this machine, so every `docker` command needs `sudo`.

**1. Secrets** (once). They are files in `day-12/secrets/`, which git ignores:

```bash
cd day-12
mkdir -p -m 700 secrets
openssl rand -hex 24 | tr -d '\n' > secrets/db_password
printf 'postgresql+psycopg://app:%s@db:5432/task_tracker_auth' "$(cat secrets/db_password)" > secrets/database_url
openssl rand -base64 48 | tr -d '\n' > secrets/jwt_secret_key
chmod 644 secrets/*
```

The password is hex, so it can go into the database URL without escaping. Why the files are `644` inside a `700` folder: [§5](#5-build-arguments-environment-variables-and-secrets).

**2. Build and start:**

```bash
sudo docker compose up --build -d
sudo docker compose ps
```

**3. The first admin.** Registration is public, and `make_admin` runs inside the API container:

```bash
curl -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","username":"you","full_name":"Your Name","password":"at least fifteen characters"}'
sudo docker compose exec api python -m app.make_admin you@example.com
```

Then open `http://localhost:3000` and log in.

| URL | What |
| --- | --- |
| `http://localhost:3000` | the Next.js admin (Day 11) |
| `http://localhost:8000/docs` | FastAPI's interactive docs |
| `http://localhost:8000/health` | the health check the header badge polls |

The database has no published port. Use `sudo docker compose exec db psql -U app -d task_tracker_auth`.

## Project structure

```text
day-12/
├── compose.yaml              db, migrate, api, web; two networks; one volume; three secrets
├── secrets/                  git-ignored: db_password, database_url, jwt_secret_key
├── backend/                  the Day 9 API
│   ├── Dockerfile            uv build stage → slim runtime, non-root, listens on $PORT
│   ├── .dockerignore
│   ├── app/core/config.py    now also reads secrets from /run/secrets
│   └── ...                   app/, migrations/, tests/, pyproject.toml, uv.lock
└── frontend/                 the Day 11 Next.js app
    ├── Dockerfile            deps → build → standalone runtime, non-root
    ├── .dockerignore
    ├── next.config.ts        now output: "standalone"
    └── ...                   app/, lib/, proxy.ts, package.json
```

## What changed from Day 9 and Day 11

The application code is the same. Only these changed:

| File | Change | Why |
| --- | --- | --- |
| `backend/app/core/config.py` | `secrets_dir="/run/secrets"`, only when that folder exists | read Docker secrets as files ([§5](#5-build-arguments-environment-variables-and-secrets)); no warning when running outside Docker |
| `backend/pyproject.toml`, `uv.lock` | project renamed `user-api`, no `readme` | the copy has no README of its own; only the project name changed in the lock |
| `frontend/next.config.ts` | `output: "standalone"` | the build produces a small self-contained server for the image ([§1](#1-images-and-the-two-dockerfiles)) |
| `frontend/package.json`, `package-lock.json` | package renamed `user-admin-web` | the lock still said `day-11`; only the two name fields changed |
| `.gitignore` (repo root) | `secrets/` | secret files never get committed |

---

# Part 2: Docker

## 1. Images and the two Dockerfiles

An **image** is a read-only template: a file system plus a default command. A **container** is a running instance of an image, with its own writable layer that disappears when the container is removed. Anything that must survive goes into a **volume** ([§4](#4-the-database-volume)).

Both Dockerfiles use **multi-stage builds**: one stage has the build tools, and the final stage copies over only what the app needs at runtime.

**Backend** (`backend/Dockerfile`):

| Stage | Does | Ends up in the image? |
| --- | --- | --- |
| `build` (`python:3.12-slim` + uv `0.12.3`) | `uv sync --locked --no-dev` into `/app/.venv`, compiles bytecode | only `/app` |
| runtime (`python:3.12-slim`) | copies `/app`, adds an `app` system user, runs uvicorn | yes |

- `--locked` fails the build if `uv.lock` doesn't match `pyproject.toml`, so the image always has the exact versions the tests ran with.
- `--no-dev` leaves out pytest and ruff.
- Both stages use the same base image, because the virtual environment's `python` is a link to the base image's interpreter.

**Frontend** (`frontend/Dockerfile`):

| Stage | Does |
| --- | --- |
| `deps` (`node:24-alpine`) | `npm ci` from the lockfile |
| `build` | `npm run build` with `NEXT_PUBLIC_API_URL` as a build argument |
| runtime | copies only `.next/standalone` and `.next/static`, runs `node server.js` as the `node` user |

`output: "standalone"` makes `next build` trace which files the server really imports and copy them, with a minimal `node_modules`, into `.next/standalone`. Measured on this project: **63 MB** for the standalone folder, against **640 MB** for the full `node_modules`. The static files (`.next/static`) aren't part of it and are copied separately. Without that line the pages load without CSS or JavaScript.

`HOSTNAME=0.0.0.0` in the runtime stage is needed because Docker sets `HOSTNAME` to the container id, and the standalone server listens on whatever address `HOSTNAME` resolves to. `0.0.0.0` means every interface, including `127.0.0.1`, which the health check uses.

**Node 24, not 20.** Day 10 and Day 11 ran on the local Node 20, which reached end of life on 30 April 2026. Node 24 is an LTS line supported until April 2028.

**Layer caching.** Each instruction creates a layer, and Docker reuses a layer if nothing it depends on changed. That is why both Dockerfiles copy the lockfiles and install dependencies **before** `COPY . .`. A code change then only rebuilds the last steps, and the slow dependency install comes from the cache. `RUN --mount=type=cache` also keeps uv's and npm's download caches between builds without putting them in the image.

**`.dockerignore`** keeps files out of the build context: `.venv`, `node_modules` and `.next` (large and platform-specific), `.env` files (secrets), tests and caches. Without it, `COPY . .` would send a local `.env` into the image.

**Non-root users.** Both containers run as an unprivileged user (`app` and `node`). If someone breaks into the app, they don't get root inside the container.

**`$PORT`.** The backend starts with `uvicorn ... --port ${PORT:-8000}`. Compose uses the default 8000; Cloud Run sets `PORT=8080` and expects the container to listen on it. A container that ignores `PORT` is one of the classic Cloud Run startup failures (step 2). The command runs through `sh -c "exec ..."` because the exec form (`["uvicorn", ...]`) doesn't expand variables, and `exec` makes uvicorn process 1, so it receives `docker stop`'s `SIGTERM` and shuts down cleanly.

## 2. The Compose file: four services

| Service | Image | Job | Published port |
| --- | --- | --- | --- |
| `db` | `postgres:18` | the database, data in the `pgdata` volume | none |
| `migrate` | `user-admin-api:dev` | runs `alembic upgrade head` once, then exits | none |
| `api` | `user-admin-api:dev` | FastAPI on port 8000 | `127.0.0.1:8000` |
| `web` | `user-admin-web:dev` | Next.js on port 3000 | `127.0.0.1:3000` |

`migrate` and `api` are built from the same Dockerfile and share one image; only the command differs. Running migrations as their own one-off service, instead of at the start of every API container, means two API containers can't race to migrate the same database. Cloud Run has the same idea in **Cloud Run jobs**.

Ports are published on `127.0.0.1` only. `"8000:8000"` would listen on every network interface, so other machines on the same Wi-Fi could reach the API.

## 3. Networks: who can reach whom

```text
             host: 127.0.0.1:3000          127.0.0.1:8000
                        │                         │
   ┌─── frontend network ┼─────────────────────────┼───┐
   │                  ┌─────┐   http://api:8000  ┌─────┐
   │                  │ web │ ─────────────────▶ │ api │
   │                  └─────┘                    └──┬──┘
   └────────────────────────────────────────────────┼──┘
   ┌─── backend network (internal: no internet) ────┼──┐
   │           ┌─────────┐   db:5432                │  │
   │           │ migrate │ ───────▶ ┌────┐ ◀────────┘  │
   │           └─────────┘          │ db │             │
   │                                └────┘             │
   └───────────────────────────────────────────────────┘
```

- Compose gives every network a DNS server, and each service is reachable **by its name**: the web server calls `http://api:8000`, the API connects to `db:5432`.
- `web` is only on `frontend`, so it **can't reach the database at all**. If the Next.js server were compromised, PostgreSQL would still be out of reach.
- `backend` is `internal: true`: containers on it get no route to the internet. The database never needs one. The API is on both networks, so it can still reach the internet through `frontend`, which the GCS step will need.

## 4. The database volume

`pgdata` is a **named volume**: storage that Docker manages and that outlives containers. `docker compose down` removes the containers but keeps the volume, so the users are still there after `up`. Only `docker compose down -v` deletes it.

It is mounted at `/var/lib/postgresql`, **not** `/var/lib/postgresql/data`. The official image changed this in PostgreSQL 18: the data now lives in `/var/lib/postgresql/18/docker`, and the image's declared volume moved up to `/var/lib/postgresql`. Mounting the old path on 18 leaves the real data in an anonymous volume that a re-created container won't find.

| | Named volume (`pgdata`) | Bind mount (`./data:/var/lib/...`) |
| --- | --- | --- |
| Where | managed by Docker | a folder you choose |
| Permissions | set up by the image | your folder's owner must match the container user |
| Good for | database files | source code for live reload, config files |

## 5. Build arguments, environment variables and secrets

Configuration comes in three kinds, and each goes in a different place:

| Kind | Example | Where it goes | Visible in |
| --- | --- | --- | --- |
| **Build argument**: known when the image is built | `NEXT_PUBLIC_API_URL` | `build.args` in Compose, `ARG` in the Dockerfile | the image; Next.js pastes it into the browser bundle |
| **Environment variable**: non-secret runtime setting | `API_URL=http://api:8000`, `CORS_ORIGINS` | `environment:` | `docker inspect`, `/proc/<pid>/environ`, crash reports |
| **Secret** | database password, JWT key | `secrets:` → a file in `/run/secrets/` | only inside the container that lists it |

**`NEXT_PUBLIC_API_URL` has to be a build argument.** Day 11 showed that Next.js inlines it into the JavaScript at build time. Setting it as a runtime environment variable on the container changes nothing in the browser. The same image therefore can't be reused for a different public API URL; it has to be rebuilt. `API_URL`, read by the Next.js server per request, is a normal runtime variable, and here it is the container name `api`, which only works inside the Compose network. These are exactly Day 11's "two API URLs".

**Why secrets are files, not environment variables.** An environment variable is shown by `docker inspect`, inherited by every child process, and often included in crash dumps and debug pages. A secret file is visible only in the containers that list it, and only to code that opens it.

- **The backend** reads them with pydantic-settings' `secrets_dir`. A file named `/run/secrets/jwt_secret_key` fills the `jwt_secret_key` setting, so the app code didn't change. Environment variables still win over files, which keeps the tests and local runs working as before.
- **PostgreSQL** reads `POSTGRES_PASSWORD_FILE`, the official image's `_FILE` convention for the same purpose.
- **`database_url` repeats the password** from `db_password`. That's why the setup commands create both from one random value.

**File permissions.** Compose (outside Swarm) mounts a file secret as a plain bind mount, and the Compose spec notes that `uid`, `gid` and `mode` aren't applied in that case. The container sees the file with its permissions from this machine. PostgreSQL reads the file as the `postgres` user and the API as `app`, neither of which is you, so the files must be readable by others (`644`). The `secrets/` folder is `700`, so other users of this machine still can't open them.

**Never in the image.** A secret copied into an image stays in its layer even if a later step deletes it, and anyone who pulls the image can extract it. `.dockerignore` excludes `.env` files for that reason.

## 6. Health checks, start order and restarts

`depends_on` alone only waits for a container to **start**, not to be **ready**. With conditions, Compose waits for the right thing:

```text
db           healthy (pg_isready answers)
 └─ migrate  completed successfully (alembic exit code 0)
     └─ api  healthy (GET /health answers 200)
         └─ web  starts, healthy when /login answers
```

| Service | Health check | Why that command |
| --- | --- | --- |
| `db` | `pg_isready -U app -d task_tracker_auth` | ships with the image |
| `api` | Python `urllib` GET of `/health` | the slim image has no `curl`; Python is already there |
| `web` | `wget --spider /login` | Alpine's BusyBox includes `wget` |

`start_period` gives an app time to boot before failed checks count. A container whose check fails `retries` times in a row is marked **unhealthy**. Compose doesn't restart unhealthy containers by itself, but `docker compose ps` shows the state, and `depends_on` won't start the next service.

`restart: unless-stopped` restarts a container whenever it exits, unless you stopped it. If the API crashes at startup, for example because the database is unreachable (the startup check in `app/main.py` fails), Docker starts it again and again. That is the "container keeps restarting" exercise of step 2. `migrate` has no restart policy, because a one-off job should fail visibly instead of looping.

## 7. Everyday commands

| Command | Does |
| --- | --- |
| `docker compose up --build -d` | build what changed, start everything in the background |
| `docker compose ps` (`-a` to include exited) | state and health of each service |
| `docker compose logs -f api` | follow one service's output |
| `docker compose exec api sh` | a shell inside the running API container |
| `docker compose exec db psql -U app -d task_tracker_auth` | SQL prompt in the database |
| `docker compose restart api` | restart one service |
| `docker compose down` | stop and remove containers and networks; keep the volume |
| `docker compose down -v` | ...and delete the database volume |
| `docker image ls 'user-admin-*'` | the two built images and their sizes |

---

## Checks so far

**First run of the stack** (`sudo docker compose up --build -d`; the `CREATED` column is left out below):

```text
$ docker compose ps -a
NAME                   IMAGE                COMMAND                  SERVICE   STATUS                        PORTS
user-admin-api-1       user-admin-api:dev   "sh -c 'exec uvicorn…"   api       Up 56 seconds (healthy)       127.0.0.1:8000->8000/tcp
user-admin-db-1        postgres:18          "docker-entrypoint.s…"   db        Up About a minute (healthy)   5432/tcp
user-admin-migrate-1   user-admin-api:dev   "alembic upgrade head"   migrate   Exited (0) 56 seconds ago
user-admin-web-1       user-admin-web:dev   "docker-entrypoint.s…"   web       Up 50 seconds (healthy)       127.0.0.1:3000->3000/tcp
```

- `migrate` ran the five Alembic migrations and **exited with 0**, and only then did `api` start: `depends_on` with `service_completed_successfully` at work.
- `db` shows `5432/tcp` without a host address: the port exists inside the network but isn't published.
- `api` logs `Uvicorn running on http://0.0.0.0:8000`, then a `GET /health` from `127.0.0.1` every 10 seconds: that is the health check, running inside the container.

| Check | Command | Result |
| --- | --- | --- |
| Image sizes | `docker image ls 'user-admin-*'` | API: 359 MB on disk, 82.3 MB content. Web: 322 MB on disk, 83 MB content. Content size is the compressed layers, roughly what a push or pull transfers |
| Non-root | `docker compose exec api id` / `web id` | `uid=999(app)` and `uid=1000(node)` |
| Network isolation | `docker compose exec web wget -qO- -T 3 http://db:5432` | `wget: bad address 'db:5432'`. The web container can't even resolve the name `db`, because it isn't on the `backend` network |
| No secrets in the environment | `docker inspect user-admin-api-1 --format '{{range .Config.Env}}{{println .}}{{end}}'` | only `CORS_ORIGINS`, `PATH`, `PYTHONUNBUFFERED` and the Python image's own variables. `GPG_KEY` there is the public id of the key that signs Python releases, not a secret |
| Published ports, from the host | `curl localhost:8000/health`, `curl localhost:3000/login` | `{"status":"ok","app":"User API"}`; 200 |
| CORS for the badge | `curl -H "Origin: http://localhost:3000" localhost:8000/health` | `access-control-allow-origin: http://localhost:3000` |
| Proxy inside the container | `curl localhost:3000/users` | 307 to `/login` |
| Day 11's browser test (Playwright), pointed at the containers | test users registered through the API, the admin promoted with `docker compose exec api python -m app.make_admin` | **37 / 37**, run twice |

**Before Docker was available** (checked without a daemon):

| Check | Result |
| --- | --- |
| `docker compose config --quiet` (parses and validates the file) | valid |
| Frontend standalone build (`npm run build`, Node 22) | `.next/standalone` 63 MB; route table as on Day 11 |
| Standalone server started the way the image does (`HOSTNAME=0.0.0.0 PORT=3100 node server.js`, static files copied beside it) | `/login` 200, `/users` 307 to `/login`, CSS 200 |
| Backend `ruff check` and `ruff format --check` | clean |
| Backend `pytest --cov` | 156 passed, 100% coverage. One test failed only because the scratch database was PostgreSQL 16 with a `uuidv7()` stand-in that returns version-4 ids; the containers use PostgreSQL 18 |
