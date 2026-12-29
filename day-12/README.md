# Day 12: Debugging, Docker, Deployment, CI/CD & GCS

The full stack from the last days, in containers: the FastAPI user API (Day 7, layered on Day 8, tested on Day 9), the Next.js admin frontend (Day 11) and PostgreSQL 18. On top of that: private file uploads to Google Cloud Storage with signed download URLs (against a local emulator), a GitHub Actions workflow that lints, tests, builds and smoke-tests every pull request, and the debugging exercises.

The work is done step by step, and this README grows with it.

## Progress

| Step | What | Status |
| --- | --- | --- |
| 1 | Docker: two Dockerfiles, a Compose file with networks, a volume and secrets | done: stack healthy, Day 11 browser test 37 / 37 against the containers |
| 2 | Docker debugging: a container that keeps restarting, Cloud Run-style startup failures | done: [§8](#8-exercise-the-container-that-keeps-restarting) and [§9](#9-exercise-a-cloud-run-deployment-that-returns-5xx) |
| 3 | GCS upload endpoint with signed URLs (local emulator first, real bucket at the end) | done with the emulator: [§10](#10-private-files-in-cloud-storage)–[§14](#14-the-my-files-page); a real bucket comes at the end |
| 4 | GitHub Actions: ruff, tests and image builds on every pull request | done: the first run on pull request #1 passed in 3 min 36 s ([§15](#15-the-github-actions-workflow)) |
| 5 | Debugging exercises: browser → API, slow endpoint and `EXPLAIN`, `git bisect`, intermittent timeout | done: [§16](#16-exercise-the-button-that-seems-to-work)–[§19](#19-exercise-the-request-that-sometimes-times-out); two real fixes came out of it (an index for the user list, and uploads no longer hold a database connection) |
| 6 | Root-cause investigation of a feature broken by someone else | done: found and fixed in the broken copy ([§20](#20-assignment-a-feature-someone-else-broke)); matches the sealed answer key |

## Contents

- [Run it with Docker](#run-it-with-docker)
- [Project structure](#project-structure)
- [What changed from Day 9 and Day 11](#what-changed-from-day-9-and-day-11)
- **Docker**
  1. [Images and the two Dockerfiles](#1-images-and-the-two-dockerfiles)
  2. [The Compose file: four services](#2-the-compose-file-four-services)
  3. [Networks: who can reach whom](#3-networks-who-can-reach-whom)
  4. [The database volume](#4-the-database-volume)
  5. [Build arguments, environment variables and secrets](#5-build-arguments-environment-variables-and-secrets)
  6. [Health checks, start order and restarts](#6-health-checks-start-order-and-restarts)
  7. [Everyday commands](#7-everyday-commands)
- **Debugging exercises**
  8. [Exercise: the container that keeps restarting](#8-exercise-the-container-that-keeps-restarting)
  9. [Exercise: a Cloud Run deployment that returns 5xx](#9-exercise-a-cloud-run-deployment-that-returns-5xx)
- **Cloud Storage uploads**
  10. [Private files in Cloud Storage](#10-private-files-in-cloud-storage)
  11. [Signed URLs, and who signs them](#11-signed-urls-and-who-signs-them)
  12. [Checking an upload](#12-checking-an-upload)
  13. [The emulator in Compose](#13-the-emulator-in-compose)
  14. [The My files page](#14-the-my-files-page)
- **Continuous integration**
  15. [The GitHub Actions workflow](#15-the-github-actions-workflow)
- **More debugging exercises**
  16. [Exercise: the button that seems to work](#16-exercise-the-button-that-seems-to-work)
  17. [Exercise: the endpoint that got slow](#17-exercise-the-endpoint-that-got-slow)
  18. [Exercise: it worked yesterday](#18-exercise-it-worked-yesterday)
  19. [Exercise: the request that sometimes times out](#19-exercise-the-request-that-sometimes-times-out)
- **Root-cause investigation**
  20. [Assignment: a feature someone else broke](#20-assignment-a-feature-someone-else-broke)
- [Checks so far](#checks-so-far)

## Run it with Docker

Your user isn't in the `docker` group on this machine, so every `docker` command needs `sudo`.

**1. Secrets** (once). Files in `day-12/secrets/`, which git ignores:

```bash
bash day-12/scripts/make-secrets.sh
```

It creates whatever is missing and keeps what exists:

| File | Content |
| --- | --- |
| `db_password` | 48 random hex characters, so it fits into a URL without escaping |
| `database_url` | the API's database URL, with that password (rewritten whenever a new password is made) |
| `jwt_secret_key` | 64 random characters that sign the login tokens |
| `gcs_signer.json` | a throwaway service-account key that only signs download URLs for the local emulator ([§11](#11-signed-urls-and-who-signs-them)); not a real Google account |

The folder is `700` and the files `644`; [§5](#5-build-arguments-environment-variables-and-secrets) explains why. PostgreSQL reads the password only when it creates the database, so a new `db_password` doesn't change an existing `pgdata` volume. That would need `docker compose down -v`, which deletes the data.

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
| `http://localhost:3000/files` | upload files and download them through signed URLs (any logged-in user) |
| `http://localhost:4443/storage/v1/b/user-files/o` | the emulator's object list, to see what is stored |

The database has no published port. Use `sudo docker compose exec db psql -U app -d task_tracker_auth`.

## Project structure

```text
.github/workflows/day-12-ci.yml   CI for this folder (§15); GitHub only reads workflows here
day-12/
├── compose.yaml                db, migrate, api, gcs, web; three networks; two volumes; four secrets
├── secrets/                    git-ignored: db_password, database_url, jwt_secret_key, gcs_signer.json
├── debug/                      broken overrides, patches, a slow proxy and helpers for the exercises (§8–§9, §16–§20)
├── scripts/                    make-secrets.sh, smoke-test.sh (also used by CI)
├── docs/                       screenshots
├── backend/                    the Day 9 API
│   ├── Dockerfile              uv build stage → slim runtime, non-root, listens on $PORT
│   ├── app/
│   │   ├── core/config.py      reads /run/secrets; gcs_bucket, gcs_public_url
│   │   ├── storage/gcs.py      the only code that talks to Cloud Storage: upload, sign
│   │   ├── services/file.py    the rules: size, type from the bytes, names, who may download
│   │   ├── repositories/file.py
│   │   ├── schemas/file.py     FileRead, FileUrl
│   │   ├── api/v1/files.py     POST /files, GET /files, GET /files/{id}/url
│   │   └── db/models.py        + StoredFile (table "files")
│   ├── migrations/versions/    + add files table
│   └── tests/                  + tests for files in storage/, services/, repositories/, api/
└── frontend/                   the Day 11 Next.js app
    ├── Dockerfile              deps → build → standalone runtime, non-root
    ├── next.config.ts          output: "standalone", Server Action body limit 6 MB
    ├── app/files/              page.tsx, error.tsx, [id]/download/route.ts
    ├── app/ui/                 + upload-form.tsx, logout-button.tsx, error-panel.tsx
    └── lib/                    + api.listFiles / uploadFile / fileUrl, the uploadFile action
```

## What changed from Day 9 and Day 11

For Docker (step 1) the application code stayed the same; only the files below changed. The uploads of step 3 are new code, described in [§10](#10-private-files-in-cloud-storage)–[§14](#14-the-my-files-page).

| File | Change | Why |
| --- | --- | --- |
| `backend/app/core/config.py` | `secrets_dir="/run/secrets"`, only when that folder exists | read Docker secrets as files ([§5](#5-build-arguments-environment-variables-and-secrets)); no warning when running outside Docker |
| `backend/pyproject.toml`, `uv.lock` | project renamed `user-api`, no `readme` | the copy has no README of its own; only the project name changed in the lock |
| `frontend/next.config.ts` | `output: "standalone"` | the build produces a small self-contained server for the image ([§1](#1-images-and-the-two-dockerfiles)) |
| `frontend/package.json`, `package-lock.json` | package renamed `user-admin-web` | the lock still said `day-11`; only the two name fields changed |
| `.gitignore` (repo root) | `secrets/` | secret files never get committed |
| `frontend/proxy.ts` | the matcher also covers `/files` | the new page is protected the same way as `/users` |
| `frontend/app/users/page.tsx`, `error.tsx` | logout button and error panel moved into shared components; dates in UTC; a link to the member's files | reused by the files page ([§14](#14-the-my-files-page)) |

---

# Docker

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

**Checked:** after `docker compose down` and `up -d`, the new `migrate` container printed only `Context impl PostgresqlImpl.` and `Will assume transactional DDL.`, with no `Running upgrade` lines, because the tables were still there. The test admin could still log in, was still an admin, and the API still listed all 14 test users.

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

# Debugging exercises

## 8. Exercise: the container that keeps restarting

> *An application works locally but the container keeps restarting. Use logs, inspect, environment variables, and exec to identify the issue.*

**The setup.** `debug/restart-loop.yaml` adds one line to the API service. It's the kind of change someone makes after copying their local `.env` into the Compose file:

```yaml
services:
  api:
    environment:
      DATABASE_URL: postgresql+psycopg://app@localhost:5432/task_tracker_auth
```

On the host this URL works, because a local PostgreSQL listens on `localhost:5432`. It was applied while the database container was healthy:

```bash
docker compose -f compose.yaml -f debug/restart-loop.yaml up -d --no-deps api
```

The second `-f` merges the override into `compose.yaml`, and `--no-deps` recreates only the API. Everything below was captured 30 seconds later.

### Step 1: the symptom

```text
$ docker compose ps
NAME               STATUS                         PORTS
user-admin-api-1   Restarting (3) 7 seconds ago
user-admin-db-1    Up 43 seconds (healthy)        5432/tcp
user-admin-web-1   Up 31 seconds (healthy)        127.0.0.1:3000->3000/tcp
```

- `Restarting (3)`: the number is the **exit code** of the last run.
- A single `ps` can be misleading. In an earlier attempt, the same broken container happened to be caught between two crashes and showed `Up Less than a second (health: starting)`. The restart count ([Step 3](#step-3-how-it-dies-and-how-often)) is more reliable.
- `web` says **healthy** while the API is down, because its health check only loads `/login`, which doesn't call the API. A health check only proves what it checks.

### Step 2: the logs, read from the bottom up

```text
$ docker compose logs --no-color --tail 12 api
sqlalchemy.exc.OperationalError: (psycopg.OperationalError) connection failed: connection to server at "127.0.0.1", port 5432 failed: Connection refused
	Is the server running on that host and accepting TCP/IP connections?
Multiple connection attempts failed. All failures were:
- host: 'localhost', port: 5432, hostaddr: '::1': connection failed: connection to server at "::1", port 5432 failed: Connection refused
- host: 'localhost', port: 5432, hostaddr: '127.0.0.1': connection failed: connection to server at "127.0.0.1", port 5432 failed: Connection refused
(Background on this error at: https://sqlalche.me/e/20/e3q8)

ERROR:    Application startup failed. Exiting.
```

- The **last line** is the outcome: uvicorn gave up during startup.
- The **exception** is the reason: nothing accepts connections on port 5432 at `localhost`. psycopg tried both addresses `localhost` resolves to, IPv6 `::1` and IPv4 `127.0.0.1`.
- "Connection **refused**" means the address answered but nothing listens on that port. It differs from a timeout (no answer at all) and from "could not translate host name" (DNS failed).

The crash happens at startup because `app/main.py` checks the database before serving the first request. Without that check, the API would come up "healthy" (`/health` doesn't touch the database) and fail every real request with a 500, which is much harder to notice.

### Step 3: how it dies, and how often

```text
$ docker inspect user-admin-api-1 --format 'status={{.State.Status}} exit={{.State.ExitCode}} restarts={{.RestartCount}}'
status=restarting exit=3 restarts=8
```

Exit code 3 is uvicorn's `STARTUP_FAILURE` (from `uvicorn/config.py`): the app's lifespan raised an exception. `docker events` lists each death with its time and exit code (labels shortened):

```text
$ docker events --since 40s --until "$(date +%s)" --filter container=user-admin-api-1 --filter event=die
00:34:32.97 container die 1c2a0734… (…project.config_files=…/compose.yaml, execDuration=6, exitCode=0, …)
00:34:34.41 container die 26166757… (…project.config_files=…/compose.yaml,…/debug/restart-loop.yaml, execDuration=1, exitCode=3, …)
00:34:35.82 container die 26166757… (… exitCode=3 …)
…six more…
00:34:56.27 container die 26166757… (… exitCode=3 …)
```

- The first line is the **healthy** API being replaced. It exited with **0**, because `exec` in the Dockerfile's `CMD` lets uvicorn receive `SIGTERM` and shut down cleanly.
- The `com.docker.compose.project.config_files` label records which files created a container. The healthy one came from `compose.yaml` alone; the broken one from `compose.yaml` **and** `debug/restart-loop.yaml`. On a real machine, this label answers "who changed what?". `docker compose config api` prints the merged result.

The times show Docker's restart delay at work:

| Death | Time | Gap since the last one | = about 1.3 s of startup + Docker's delay |
| --- | --- | --- | --- |
| 1 | 00:34:34.41 | | |
| 2 | 00:34:35.82 | 1.41 s | 0.1 s |
| 3 | 00:34:37.38 | 1.55 s | 0.2 s |
| 4 | 00:34:39.09 | 1.71 s | 0.4 s |
| 5 | 00:34:41.20 | 2.11 s | 0.8 s |
| 6 | 00:34:44.10 | 2.90 s | 1.6 s |
| 7 | 00:34:48.57 | 4.46 s | 3.2 s |
| 8 | 00:34:56.27 | 7.70 s | 6.4 s |

Docker's documentation describes exactly this: the delay starts at 100 ms and doubles before each restart, up to 1 minute, and resets to 100 ms once a container stays up for 10 seconds. The ninth restart was due 12.8 s later, which is why `ps` said `Restarting (3) 7 seconds ago`.

### Step 4: `exec` doesn't work, so `run` a twin

```text
$ docker compose exec -T api true
Error response from daemon: Container 26166757… is restarting, wait until the container is running
```

You can't get into a container that dies every second. `docker compose run` starts a **new** container from the same service definition: same image, environment, secrets and networks, but with your command instead of uvicorn. `debug/check-db.sh` is fed through stdin, so nothing has to be quoted:

```text
$ docker compose -f compose.yaml -f debug/restart-loop.yaml run --rm --no-deps -T api sh < debug/check-db.sh
env DATABASE_URL:    postgresql+psycopg://app@localhost:5432/task_tracker_auth
secret database_url: postgresql+psycopg://app:***@db:5432/task_tracker_auth
::1             localhost ip6-localhost ip6-loopback
172.18.0.2      db
localhost:5432 ConnectionRefusedError(111, 'Connection refused')
db:5432 reachable
```

The script masks the password before printing the secret.

### Root cause

Two facts together:

1. **Inside a container, `localhost` is the container itself**, not the machine running Docker. Nothing listens on port 5432 in the API container. The database is a different container, reachable by its service name `db` (here `172.18.0.2` on the `backend` network).
2. **The correct URL was there all along**, in `/run/secrets/database_url`, but an **environment variable wins over a secret file**. pydantic-settings reads, in order: values passed in code, environment variables, the `.env` file, the secrets folder, then defaults. The added line silently replaced the right value.

"It works locally" is true: on the host, `localhost:5432` really is a PostgreSQL server. The same text points somewhere else inside a container.

**Workarounds that would hide the symptom without fixing anything:**

- `restart: "no"` stops the loop, not the bug.
- Retrying the database longer at startup would retry forever.
- Removing the startup check would trade the restart loop for a "healthy" API that answers every request with a 500.
- Publishing the database on the host and using `host.docker.internal` would make it work, by sending container traffic out through the host. It also exposes the database port, which the networks were designed to avoid ([§3](#3-networks-who-can-reach-whom)).

### Fix

Delete the line, so the secret file is the only place the URL comes from, and recreate the API from `compose.yaml` alone:

```text
$ docker compose up -d --no-deps api
$ docker compose ps
user-admin-api-1   Up 15 seconds (healthy)   127.0.0.1:8000->8000/tcp
$ docker inspect user-admin-api-1 --format 'status={{.State.Status}} restarts={{.RestartCount}} health={{.State.Health.Status}}'
status=running restarts=0 health=healthy
$ curl -s localhost:8000/health
{"status":"ok","app":"User API"}
```

### A checklist for any restarting container

| # | Command | Answers |
| --- | --- | --- |
| 1 | `docker compose ps -a` | Is it `Restarting (code)`, `Exited (code)` or `unhealthy`? |
| 2 | `docker compose logs --tail 50 <service>` | What did it print before dying? Read from the bottom up |
| 3 | `docker inspect <container> --format '{{.State.ExitCode}} {{.RestartCount}}'` | How does it end, and how often? |
| 4 | `docker events --filter container=<container> --filter event=die` | When did each run end, with which exit code, from which config files? |
| 5 | `docker compose config <service>` | What Compose really uses after merging files, variables and overrides |
| 6 | `docker compose run --rm --no-deps <service> sh` | A shell with the identical setup, when `exec` isn't possible |
| 7 | `getent hosts <name>`, a socket test | Is it DNS, a refused connection, or a timeout? |

**Common exit codes:**

| Code | Usually means |
| --- | --- |
| 0 | a normal exit, e.g. after `SIGTERM` was handled |
| 1 | an uncaught exception, e.g. a missing setting when the app is imported |
| 3 | uvicorn: the application's startup failed |
| 125 | Docker itself couldn't create or start the container |
| 126 | the command exists but isn't executable |
| 127 | the command wasn't found |
| 137 | killed with `SIGKILL` (128 + 9): out of memory, or `docker stop` ran out of patience |
| 143 | terminated by `SIGTERM` (128 + 15) without handling it |

## 9. Exercise: a Cloud Run deployment that returns 5xx

> *A Cloud Run deployment returns 5xx errors. Trace the issue through revision logs, health checks, configuration, and application startup.*

Nothing is deployed to Google Cloud yet (that comes at the end, with a real project). Cloud Run runs ordinary container images, though, so each failure below was reproduced by running **the same image** the way Cloud Run runs it. [§9.4](#94-the-same-investigation-on-cloud-run) maps each local command to its Cloud Run counterpart.

### 9.1 Cloud Run's container contract

Cloud Run's container contract says the container must listen on **`0.0.0.0`**, never `127.0.0.1`, on the port in the **`PORT`** variable (8080 unless configured). Shutdown is a **`SIGTERM`**, then a **`SIGKILL`** 10 seconds later. Each rule was broken on purpose, with extra copies of the API started next to the stack:

```bash
docker compose run -d --no-deps --name cr-fixed -e PORT=8081 -p 127.0.0.1:8081:8081 \
  api uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`-e PORT=...` plays Cloud Run's part. Each case was tested only after its log said `Uvicorn running`:

| Case | `PORT` | Command | Ready after | `curl` to `PORT` from outside | The log says |
| --- | --- | --- | --- | --- | --- |
| A1: the Dockerfile's `CMD` | 8080 | (default) | 1.1 s | **200** `{"status":"ok","app":"User API"}` | `Uvicorn running on http://0.0.0.0:8080` |
| A2: hard-coded port | 8081 | `uvicorn ... --port 8000` | 1.2 s | `curl: (56) Recv failure: Connection reset by peer` | `Uvicorn running on http://0.0.0.0:8000` |
| A3: listens on loopback | 8082 | `uvicorn ... --host 127.0.0.1 --port 8082` | 1.2 s | `curl: (56) Recv failure: Connection reset by peer` | `Uvicorn running on http://127.0.0.1:8082` |
| A4: no secrets | 8080 | `docker run --rm -e PORT=8080 user-admin-api:dev` | never, **exit 1** | - | `ValidationError: 2 validation errors for Settings`, `database_url Field required`, `jwt_secret_key Field required` |

- **In A2 and A3 the app itself is fine.** Inside the containers, `urlopen('http://127.0.0.1:8000/health')` (A2) and `urlopen('http://127.0.0.1:8082/health')` (A3) both returned `{"status":"ok"}`. The app just listens somewhere other than where the traffic arrives. That's why its own logs look perfectly normal.
- **A "reset", not "refused":** Docker's port forwarder accepted the connection on the host, found nothing listening behind it in the container, and closed it.
- **On Cloud Run**, A2 and A3 never pass the default TCP startup probe, and the deployment stops with: *"Revision REVISION_NAME is not ready and cannot serve traffic. The user provided container failed to start and listen on port defined by PORT=8080 environment variable within the allocated timeout."* The new revision never receives traffic. If an older revision exists, it keeps serving.
- **A4** is what a missing secret looks like: the settings fail while the app is imported, before uvicorn even listens. On Cloud Run the usual causes are a secret that isn't attached to the service, a misspelled variable name, or a service account without permission to read the secret.

**The first attempt at this test was wrong.** It waited a fixed 5 seconds before calling `curl`, and even the correct container A1 "failed", with not a single log line yet. Waiting for a **condition** (the `Uvicorn running` line) instead of a **duration** made every result unambiguous. It's the same principle as health checks and `depends_on: condition`, and it comes back in the intermittent-failure exercise: a fixed sleep is a race.

**Shutdown (A5).** A second container started uvicorn through a shell that stays process 1, `sh -c 'uvicorn ...; echo "uvicorn exited"'`, and both were stopped with `docker stop`:

| | A1: `CMD` with `exec` | A5: shell without `exec` |
| --- | --- | --- |
| Process 1 (`/proc/1/cmdline`) | `/app/.venv/bin/python /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8080` | `sh -c uvicorn app.main:app --host 0.0.0.0 --port 8000; echo "uvicorn exited"` |
| `docker stop` took | **0.5 s** | **10.1 s** |
| Exit code | **0** | **137** (128 + 9, `SIGKILL`) |
| Last log lines | `Waiting for application shutdown.` → `app shutdown app=User API` → `Application shutdown complete.` → `Finished server process [1]` | nothing after startup: uvicorn was never told to stop |

`docker stop` sends `SIGTERM` to process 1, waits 10 seconds, then sends `SIGKILL`. Linux treats process 1 specially: a signal it has no handler for is ignored. `sh` doesn't pass `SIGTERM` on to its child, so uvicorn never heard about it. Its shutdown code (closing the database pool) never ran, and requests in progress would have been cut off. Cloud Run does exactly the same: `SIGTERM`, 10 seconds, `SIGKILL`. The fix is the `exec` in the Dockerfile's `CMD`, the exec form `["uvicorn", ...]`, or a small init process (`docker run --init`).

### 9.2 Healthy, but every request is a 500

The API was running and healthy. Then the database was stopped:

```text
$ login with a wrong password (before)
{"detail":"Incorrect email or password"} [401]

$ docker compose stop db

$ login with a wrong password
{"detail":"Internal server error"} [500]
$ curl localhost:8000/health
{"status":"ok","app":"User API"}
$ docker compose ps
user-admin-api-1   Up 44 minutes (healthy)   127.0.0.1:8000->8000/tcp
user-admin-web-1   Up 44 minutes (healthy)   127.0.0.1:3000->3000/tcp
```

Everything a dashboard shows is green: the container is up, its health check passes, `/health` answers 200. Yet every request that touches the database fails. That is the most common shape of "the deployment returns 5xx": the **platform** is fine, and the **app** fails per request. Two more details:

- `db` is simply **missing** from `ps`. A stopped container is only listed with `ps -a`, so "not in the list" is itself a clue.
- The client gets a generic `Internal server error`. Day 8's error handler keeps details out of the response on purpose, so **the reason is only in the log**:

```text
$ docker compose logs --tail 14 api
  File "/app/.venv/lib/python3.12/site-packages/psycopg/_conninfo_attempts.py", line 55, in conninfo_attempts
    raise last_exc
sqlalchemy.exc.OperationalError: (psycopg.OperationalError) failed to resolve host 'db': [Errno -3] Temporary failure in name resolution
INFO:     172.19.0.1:33138 - "GET /health HTTP/1.1" 200 OK
```

The error is a **DNS failure**, not a timeout: a stopped container is removed from the network's DNS, so `db` no longer resolves and the request fails at once. A database that is up but unreachable (a firewall, say) would show up as a slow timeout instead. The `/health` line comes from `172.19.0.1`, the `frontend` network's gateway, because requests from the host arrive through the published port.

**Recovery.** After `docker compose start db` and 8 seconds:

```text
$ login with a wrong password, after the restart (1), (2), (3)
{"detail":"Incorrect email or password"} [401]
{"detail":"Incorrect email or password"} [401]
{"detail":"Incorrect email or password"} [401]
```

Not even the first request failed. The pooled connections died with the database, and `pool_pre_ping=True` in `app/db/session.py` tests each pooled connection before using it and replaces dead ones. Without it, the first request after a restart would be handed a dead connection and typically fail with an error like "server closed the connection unexpectedly" (not tested here): an intermittent 500 that is hard to reproduce.

**Lesson:** `/health` checks only that the process answers (liveness). Whether to also check the database in a **readiness** check is a trade-off. Cloud Run would then stop sending traffic to an instance whose database is down, but a short database outage would also mark every instance unhealthy at once. Either way, a 5xx with a healthy container means **read the application log**.

### 9.3 A health check that can never pass

`debug/bad-healthcheck.yaml` points the API's health check at `/healthz`, a path the API doesn't have:

```text
$ docker compose -f compose.yaml -f debug/bad-healthcheck.yaml up -d --no-deps api
$ sleep 35
$ docker compose ps
user-admin-api-1   Up 35 seconds (unhealthy)   127.0.0.1:8000->8000/tcp
```

`docker inspect` keeps the last five probe results, with their output:

```text
$ docker inspect user-admin-api-1 --format '{{json .State.Health}}'   (summarised)
status: unhealthy | failing streak: 6
01:19:24 exit 1 | urllib.error.HTTPError: HTTP Error 404: Not Found
01:19:29 exit 1 | urllib.error.HTTPError: HTTP Error 404: Not Found
01:19:34 exit 1 | urllib.error.HTTPError: HTTP Error 404: Not Found
01:19:40 exit 1 | urllib.error.HTTPError: HTTP Error 404: Not Found
01:19:45 exit 1 | urllib.error.HTTPError: HTTP Error 404: Not Found

$ curl localhost:8000/health
{"status":"ok","app":"User API"}
```

The app works; **the check is wrong**. The probe output says exactly why: a 404 on the path it calls. The consequences are real, though, because `web` waits for a healthy API:

```text
$ docker compose stop web
$ docker compose -f compose.yaml -f debug/bad-healthcheck.yaml up -d --no-recreate web
 Container user-admin-api-1 Error dependency api failed to start
 Container user-admin-web-1 not started: condition "service_healthy" of service "api" not met
dependency failed to start: container user-admin-api-1 is unhealthy
```

Going back to `compose.yaml` recreated the API with the right check (`status: healthy | failing streak: 0`), and `web` started.

**On Cloud Run** the same mistake hurts more. Docker only **reports** "unhealthy"; Cloud Run **acts** on probes:

| Probe | Cloud Run's reaction when it fails |
| --- | --- |
| Startup (default: a TCP check on `PORT`, `timeoutSeconds: 240`, `periodSeconds: 240`, `failureThreshold: 1`) | the instance never gets traffic; a new revision fails to deploy |
| Liveness (only if configured) | the container is killed with `SIGKILL`; requests still in progress get **503**; a new instance starts |

### 9.4 The same investigation on Cloud Run

Cloud Run keeps every deployment as a **revision**, and routes traffic to revisions. Each local step has a direct counterpart (`SERVICE`, `REGION` and `REVISION` are placeholders):

| Question | Locally | On Cloud Run |
| --- | --- | --- |
| What is running, and is it ready? | `docker compose ps` | `gcloud run revisions list --service SERVICE --region REGION`: one line per revision, ready or not |
| Why isn't it ready? | `docker inspect` (state, health) | `gcloud run revisions describe REVISION --region REGION`: the conditions hold the failure message |
| What did the app print? | `docker compose logs api` | `gcloud run services logs read SERVICE --region REGION --limit 50` |
| Only the errors | `logs \| grep ERROR` | `gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="SERVICE" AND severity>=ERROR' --freshness 1h` |
| Which requests failed? | the uvicorn access log | `gcloud logging read 'resource.type="cloud_run_revision" AND httpRequest.status>=500' --freshness 1h` |
| Which settings does it really use? | `docker compose config api` | `gcloud run services describe SERVICE --region REGION`: image, env vars, secret references, probes, limits |
| Health checks | `.State.Health` in `docker inspect` | the startup and liveness probes of the revision; probe failures are written to the revision's log |
| Back to the last good version | `docker compose up -d` with the old image | `gcloud run services update-traffic SERVICE --region REGION --to-revisions GOOD_REVISION=100` |
| Reproduce it | - | `docker run -e PORT=8080 -p 127.0.0.1:8080:8080 IMAGE` with the same variables, as in [§9.1](#91-cloud-runs-container-contract) |

**Which kind of 5xx, which cause:**

| Seen | Usually | Look at |
| --- | --- | --- |
| Deployment fails, the new revision is "not ready", the old one keeps serving | the container never listens on `0.0.0.0:$PORT` (A2, A3), or crashes at startup (A4) | the revision's conditions and its first log lines |
| **500** from a ready revision | the app raised an exception ([§9.2](#92-healthy-but-every-request-is-a-500)) | the application log; the stack trace is there, not in the response |
| **503** | no healthy instance could take the request: crashes, a failed liveness probe, or a container killed for using too much memory (the log says `Memory limit of ... exceeded`) | crash and probe messages in the revision log |
| **504** | the request took longer than the service's request timeout (5 minutes by default) | request latency in the request log; a slow query or a stuck call to another service |

**The order that works:** look at **which revision** serves and whether it is ready, then its **startup log**, then **configuration** (variables, secrets, probes), and only then the code. Most "Cloud Run returns 5xx" incidents end at one of the first three.

---

# Cloud Storage uploads

## 10. Private files in Cloud Storage

> *Add a GCS upload endpoint: integrate the Google Cloud Storage Python client to support file uploads and signed URLs.*

Every user, member or admin, can upload files that only they can see, and download them again through a short-lived signed URL.

| Route | Does | Answers |
| --- | --- | --- |
| `POST /api/v1/files` (multipart, field `file`) | checks and stores one file | **201** `FileRead`; 400 empty, 413 over 5 MB, 415 wrong type, 503 storage down |
| `GET /api/v1/files` | your files, newest first | **200** `[FileRead]` |
| `GET /api/v1/files/{id}/url` | a signed download URL, valid 15 minutes | **200** `{"url", "expires_at"}`; **404** if the file isn't yours (admins may fetch any) |

`FileRead` is `{id, filename, content_type, size, created_at}`. The bucket name and object path are never sent to a client.

**Where the bytes go:**

```text
upload    browser ─(form POST)─▶ Next.js Server Action ─(multipart + Bearer)─▶ FastAPI ─▶ Cloud Storage
                                                                                  └──▶ PostgreSQL (one row)

download  browser ─▶ Next.js /files/{id}/download ─▶ FastAPI: "sign a URL" ─▶ 307 redirect
          browser ─────────────────────── GET signed URL ──────────────────────▶ Cloud Storage
```

Uploads go **through** the API, so nothing is stored before it has been checked ([§12](#12-checking-an-upload)). Downloads **don't**: the API only signs a URL, and the bytes go straight from the bucket to the browser. The API never streams files, and the bucket never has to be public.

**The layers** follow Day 8's structure, with one new layer for the storage client:

| File | Layer | Job |
| --- | --- | --- |
| `app/api/v1/files.py` | API | HTTP in and out: read at most 5 MB + 1 byte of the upload, call the service |
| `app/services/file.py` | service | the rules: size, type, filename, who may download, when to commit |
| `app/repositories/file.py` | repository | the queries on the `files` table |
| `app/storage/gcs.py` | **storage** (new) | the only code that imports `google.cloud.storage`: upload, sign |
| `app/db/models.py` (`StoredFile`) + a migration | database | the `files` table: id, owner, filename, content type, size, time |

`tests/test_architecture.py` now also checks the storage layer: like `core`, it may not import FastAPI, the database or any other layer. That keeps Google's client library out of everything except one file, which the tests can replace with a fake.

**Object names come from ids, never from the filename:** `users/<owner id>/<file id>`. A filename like `../../etc/passwd` or `index.html` can't overwrite anything or land somewhere unexpected. The real name is only stored in the row, and used as the download name.

**The bytes first, then the row.** This order was changed by [§19](#19-exercise-the-request-that-sometimes-times-out), which found a problem with the first version:

1. Make the file's id in Python (`uuid.uuid4()`). It names the object: `users/<owner id>/<file id>`.
2. End the transaction that loaded the user (`commit()`), so the request doesn't keep a pooled database connection while it waits for storage.
3. Upload the bytes.
4. `INSERT` the row and `COMMIT`.

| Goes wrong at | Result |
| --- | --- |
| the upload (storage down or too slow) | 503; no row was written, so there is nothing to roll back |
| an object with that name already exists | uploads are create-only (`if_generation_match=0`), so storage refuses: 409 "A stored file already has this name", and the existing file keeps its bytes ([§20](#20-assignment-a-feature-someone-else-broke)) |
| the `INSERT` or `COMMIT`, after the upload | the object stays in the bucket without a row: an orphan. Rare (the database would have to fail in the moment after the upload), and harmless to users, but it costs storage. A lifecycle rule or a cleanup job would remove such objects |
| later: the user is deleted | `ON DELETE CASCADE` removes the rows. The objects stay under `users/<id>/`, and a real deletion would also delete that prefix |

The first version wrote the row first (`flush()`, so the database could assign a `uuidv7()` id), then uploaded, then committed. That kept the transaction, and its connection, open during the upload. [§19](#19-exercise-the-request-that-sometimes-times-out) shows what that does under load.

## 11. Signed URLs, and who signs them

A **V4 signed URL** is a normal Cloud Storage URL plus query parameters that prove someone with access to the bucket allowed this one request. Real example from the API, shortened:

```text
http://localhost:4443/user-files/users/01a2c308-…/01a2c351-…
  ?X-Goog-Algorithm=GOOG4-RSA-SHA256
  &X-Goog-Credential=local-signer%40local.iam.gserviceaccount.com%2F20261229%2F…
  &X-Goog-Date=…&X-Goog-Expires=900&X-Goog-SignedHeaders=host
  &response-content-disposition=…   (URL-encoded: attachment; filename="notes.txt"; …)
  &X-Goog-Signature=…   (512 hex characters: an RSA-2048 signature)
```

| Part | Meaning |
| --- | --- |
| `X-Goog-Credential` | which service account signed it |
| `X-Goog-Date`, `X-Goog-Expires=900` | valid for 900 s = 15 minutes from the signing time |
| `response-content-disposition` | part of the signature: Cloud Storage answers with `Content-Disposition: attachment; filename="notes.txt"`, so the browser saves the file instead of showing it |
| `X-Goog-Signature` | the signature over all of the above. Changing any part makes it invalid |

Anyone holding the URL can download the file until it expires, so it is handed out only to the owner (or an admin), and only on request. The page doesn't contain URLs; it links to `/files/{id}/download`, which asks for a fresh URL on every click.

**Signing needs a private key, or Google's help.** `FileStorage` uses Application Default Credentials (`google.auth.default()`) and picks the way to sign from what it finds:

| Where it runs | Credentials | How the URL is signed |
| --- | --- | --- |
| Local, with the emulator | `GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/gcs_signer`, a throwaway service-account key | locally with that private key, no network |
| Cloud Run | the service's own account, from the metadata server; **no key file** | `refresh()` gets a token, then Google signs through the IAM **signBlob** API. The account needs the *Service Account Token Creator* role on itself |
| A real key file | a downloaded service-account key | locally. Works, but long-lived key files are what Google advises against: they leak |

`tests/storage/test_gcs.py` covers all three paths without network access. One test signs a real URL with a freshly generated RSA key and checks the algorithm, expiry, download name and signature length.

**What the emulator changes.** `fake-gcs-server` speaks the Cloud Storage API, with three differences that matter here:

- **Requests:** the client library sends them to the emulator when `STORAGE_EMULATOR_HOST=http://gcs:4443` is set. `FileStorage` then uses anonymous credentials for those calls; the key is only for signing.
- **The URL's host:** the client would put its own endpoint, `http://gcs:4443`, into the signed URL, and the browser can't resolve `gcs`. `GCS_PUBLIC_URL=http://localhost:4443` replaces it; in production the setting is empty, and the URL points to `storage.googleapis.com`.
- **Signatures are not checked.** Tested against the running emulator:

  ```text
  signed URL                         → 200
  signature changed to 00000000…     → 200
  no query string at all             → 200
  ```

  Locally the bucket is effectively readable by anyone who can reach port 4443, which is published on `127.0.0.1` only. Expiry and tampering can only be tested against a real bucket, which is planned for the end of the day.

## 12. Checking an upload

The API never trusts what the client says about a file.

| Check | Where | Why |
| --- | --- | --- |
| **Size ≤ 5 MB** | the route reads at most 5 MB + 1 byte; the service refuses more → **413** | one extra byte is enough to know the file is too big |
| **Not empty** | service → **400** | |
| **Type from the bytes** | `detect_type()`: PNG, JPEG and PDF by their first bytes; otherwise text must be valid UTF-8 with no control characters except tabs and line breaks → else **415** | the `Content-Type` header is chosen by the client and proves nothing |
| **Clean filename** | `clean_filename()`: the last path part, no control characters or quotes, at most 200 characters | it ends up in a `Content-Disposition` header and on the page |
| **Owner or admin** | `download_url()` → **404** otherwise | "not found" also for files that exist, so ids can't be probed |

**HTML is stored as text.** `<script>alert(1)</script>` passes as UTF-8 text and is stored as `text/plain`, with the client's `text/html` ignored. Downloads are also `attachment`s. The browser never renders uploaded HTML or runs uploaded scripts, so the bucket can't be used to host pages, such as a fake login form.

**Text detection had a bug**, which the tests caught. The first version called anything that decodes as UTF-8 "text", and the 8 bytes `GIF89a\x01\x00` decode fine, so this fake GIF header counted as text. Real text never contains a NUL byte. The second rule (no control characters) closed the gap, and checking 5 MB this way takes about 18 ms.

**Limits outside the API.** The 5 MB check runs after the upload has arrived. FastAPI (Starlette) first writes a multipart upload to a temporary file, so a huge upload still costs disk and bandwidth before the API can refuse it. In front of the API there are more limits:

| Layer | Limit |
| --- | --- |
| the browser (upload form) | files over 5 MB: message, and the button is disabled |
| Next.js Server Actions | `bodySizeLimit: "6mb"` (default 1 MB); 5 MB plus multipart overhead. Over that: `Body exceeded 6mb limit.` |
| Cloud Run | 32 MiB per HTTP/1 request |
| FastAPI | 5 MB + 1 byte read, then 413 |

**Results against the containers** (`curl` as the test admin):

| Upload | Answer |
| --- | --- |
| `notes.txt` (32 bytes of text) | 201, `text/plain` |
| `red.png` (a real 4×4 PNG) | 201, `image/png` |
| `page.html` sent as `text/html` | 201, **`text/plain`** |
| `anim.gif` | 415 `Only PNG, JPEG, PDF and plain text files are accepted` |
| 5 MB + 1 byte | 413 `File is larger than 5 MB` |
| an empty file | 400 `File is empty` |
| no token | 401 `Not authenticated` |
| the member asking for the admin's file URL | 404 `File not found` |

Each signed URL downloaded a byte-identical copy, with `Content-Type` from the upload check and `Content-Disposition: attachment; filename="…"`.

## 13. The emulator in Compose

```yaml
gcs:
  image: fsouza/fake-gcs-server:1.56.1
  entrypoint:
    - sh
    - -c
    - mkdir -p /data/user-files && exec /bin/fake-gcs-server -data /data -scheme http -port 4443 -public-host localhost:4443 -external-url http://gcs:4443
  volumes: [gcsdata:/storage]
  ports: ["127.0.0.1:4443:4443"]
  networks: [storage]
```

| Piece | Why |
| --- | --- |
| `mkdir -p /data/user-files` | the emulator turns each empty folder in `/data` into an empty bucket (`generateObjectsFromFiles` in its source), so the bucket exists without an init container |
| `-scheme http` | the default is HTTPS with a self-signed certificate |
| `-public-host localhost:4443` | the emulator accepts download requests addressed to this host, which is where signed URLs point |
| `-external-url http://gcs:4443` | the address the emulator gives back for follow-up upload requests; only the API uploads |
| `gcsdata:/storage` | objects survive `docker compose down`, like the database |
| network `storage` | not `internal`, because a published port needs a normal network. Only `api` and `gcs` are on it; the web server can't reach the emulator |
| image version pinned | `latest` could change under the project without notice |

The API gets three more settings and one more secret:

```yaml
STORAGE_EMULATOR_HOST: http://gcs:4443          # read by the Google client library itself
GCS_PUBLIC_URL: http://localhost:4443           # where signed URLs point (Settings.gcs_public_url)
GOOGLE_APPLICATION_CREDENTIALS: /run/secrets/gcs_signer
```

`depends_on: gcs: condition: service_healthy` starts the API only after the emulator answers `GET /storage/v1/b`. The image grew from 359 MB to 397 MB with the Google client libraries.

**Switching to a real bucket** later changes configuration, not code: remove `STORAGE_EMULATOR_HOST`, `GCS_PUBLIC_URL` and the signer key, set `GCS_BUCKET`, and give the runtime's service account access to the bucket and permission to sign.

## 14. The My files page

![My files with three uploads and a refused GIF](docs/files-page.png)

| Piece | Kind | Does |
| --- | --- | --- |
| `app/files/page.tsx` | Server Component | `getCurrentUser()` (any role), `api.listFiles()`, the table |
| `app/ui/upload-form.tsx` | Client Component | `useActionState(uploadFile)`, a 5 MB check in the browser, the message |
| `uploadFile` in `lib/actions.ts` | Server Action | re-checks the session, sends the file to the API, `refresh()`; API errors become the message |
| `app/files/[id]/download/route.ts` | Route Handler | asks the API for a signed URL and answers **307** to it; 404 text for someone else's file; an expired session → `/login?expired=1` |
| `app/files/error.tsx` | error boundary | the shared `ErrorPanel`, "Could not load your files" |
| `proxy.ts` | Proxy | the matcher now covers `/files/:path*` too |

The header has links to *Users* and *My files*, and a member on the "Admins only" page gets a link to their files.

**Why a Route Handler for downloads.** The browser can't ask the API itself: the token is in an httpOnly cookie that only the Next.js server reads (Day 11). A Route Handler is a plain `GET` URL that can answer with a redirect, so the download link is an ordinary `<a href>` and works without JavaScript. A Server Action can't serve as a link target.

**Without JavaScript, uploading works.** `/files` has no `loading.tsx`, so the page isn't streamed, and a plain HTML form `POST` runs the Server Action and renders the page with its result. This is the opposite of `/users` on Day 11, where streaming hid the content. The browser test logged in, uploaded a file and saw "Uploaded notes.txt." with JavaScript turned off.

**A time-zone bug found by the screenshot.** The first screenshot said a file was uploaded "29 Dec 2026, 19:49", although it was 01:49 on 30 December on this machine (UTC+6):

```text
same code, two uploads a few minutes apart:
  dev server on this machine (TZ Asia/Dhaka)  →  30 Dec 2026, 01:43
  the web container (TZ UTC)                  →  29 Dec 2026, 19:49
```

Server Components format dates on the server, in **the server's** time zone, and the container runs in UTC. Nothing on the page said which zone it was. The page now formats with `timeZone: "UTC"` and adds "UTC", so the output is the same wherever the server runs. Showing each user their own time would mean formatting in the browser (a Client Component), or knowing the user's zone on the server.

---

# Continuous integration

## 15. The GitHub Actions workflow

> *Write a GitHub Actions workflow: automate linting (ruff), running tests, and building container images on pull requests.*

The workflow is `.github/workflows/day-12-ci.yml` at the **root of the repository**, because GitHub doesn't read workflows from subfolders such as `day-12/`.

**When it runs:**

- `pull_request` with `paths: day-12/**` and the workflow file itself. A pull request that only touches another day doesn't start it.
- `workflow_dispatch`: a "Run workflow" button on the Actions page, for a manual run.

**Three jobs.** Two run in parallel; the third only starts if both pass:

```text
backend   ruff check · ruff format --check · pytest --cov  (+ a PostgreSQL 18 service) ─┐
                                                                                         ├─▶ images: build both images,
frontend  npm ci · lint · typecheck · build ─────────────────────────────────────────────┘           start Compose, smoke test
```

| Job | Steps | Notes |
| --- | --- | --- |
| **backend** | `uv sync --locked`, `ruff check`, `ruff format --check`, `pytest --cov` | A `postgres:18` **service container** runs next to the job, the way `db` runs next to `api` in Compose. Its health options make the job wait until it accepts connections. `pytest` creates `task_tracker_auth_test` itself and must reach 95% coverage. On real PostgreSQL 18, `uuidv7()` exists, so the version-7 id test that failed on the scratch database passes here |
| **frontend** | `npm ci`, `npm run lint`, `npm run typecheck`, `npm run build` | Node 24, as in the Dockerfile. `npm ci` installs exactly the lockfile, unlike `npm install` |
| **images** | build `user-admin-api:dev` and `user-admin-web:dev` with Buildx, `make-secrets.sh`, `docker compose up -d --no-build`, `smoke-test.sh`, then `docker compose down -v` | The images carry the names `compose.yaml` uses, so Compose starts exactly the images that were just built (`--no-build`). If anything fails, a step prints `docker compose ps -a` and all logs |

**The smoke test** (`scripts/smoke-test.sh`) checks the running stack from the outside, with nothing but `curl`:

1. waits up to 60 s for `/health` and `/login`;
2. registers a user and logs in;
3. uploads a file, lists it, downloads it through its signed URL from the emulator, and compares the bytes;
4. checks `/login` → 200 and `/files` without a cookie → 307.

It's the same script locally: `bash day-12/scripts/smoke-test.sh` passed against the stack on this machine.

**Caches**, so a second run is faster:

| What | Key |
| --- | --- |
| uv's download cache (`setup-uv`, `enable-cache`) | `day-12/backend/uv.lock` |
| npm's download cache (`setup-node`, `cache: npm`) | `day-12/frontend/package-lock.json` |
| Docker layers (`cache-from` / `cache-to: type=gha`) | one scope per image; `mode=max` also keeps the layers of the build stages |

The Dockerfiles copy the lockfiles before the code ([§1](#1-images-and-the-two-dockerfiles)), so in CI too a code change rebuilds only the last layers.

**Safety settings:**

| Setting | Why |
| --- | --- |
| `permissions: contents: read` | the job's `GITHUB_TOKEN` can read the code and nothing else: no pushing, no commenting |
| `persist-credentials: false` on checkout | the token isn't left in `.git/config` for later steps to find |
| `concurrency` with `cancel-in-progress` | a new push to the same pull request stops the outdated run |
| `timeout-minutes` per job | a stuck job ends instead of using up to 6 hours |
| no repository secrets | every secret the stack needs is generated inside the job and deleted with it |
| actions pinned to a major version (`@v7`) | readable and gets fixes. Pinning to a commit SHA would also protect against a compromised tag, at the cost of manual updates |

**Checked locally before the first push:**

| Check | Result |
| --- | --- |
| `actionlint` 1.7.12 (via `uvx --from actionlint-py actionlint`) | no findings. A copy with `ubuntu-lates` and a wrong job name in `needs` was rejected, so it really checks |
| `check-jsonschema --builtin-schema vendor.github-workflows` | valid |
| `shellcheck` on the scripts | clean (`debug/check-db.sh` got a `#!/bin/sh` line) |
| Action inputs | each input used exists in that version's `action.yml`; all five actions run on Node 24 |
| `make-secrets.sh` in an empty copy | creates all four files; a second run changes nothing; a new password rewrites the URL to match |
| `smoke-test.sh` against the local stack | passed |

**The first run** was started by opening [pull request #1](https://github.com/ShadatHossainRony/internship/pull/1) (`day-12-docker-cicd` into `main`), on 29 December 2026 at 20:05 UTC ([run 52603146951](https://github.com/ShadatHossainRony/internship/actions/runs/52603146951)):

| Job | Result | Time |
| --- | --- | --- |
| Backend (ruff, pytest) | passed | 38 s |
| Frontend (lint, typecheck, build) | passed | 33 s |
| Docker images and smoke test | passed | 2 min 20 s |
| **Whole run** | **passed** | **3 min 36 s** |

The two checks ran side by side, and the image job started only after both had passed. It is the slowest, because it builds two images with an empty cache, pulls PostgreSQL and the emulator, and starts the stack.

**The pull request was merged while CI was still running.** It was opened at 20:05:31 and merged at 20:05:55, 24 seconds later. The run went green about 3½ minutes after that, so nothing broken reached `main` this time, but nothing stopped it either. On GitHub, a branch rule ("Require status checks to pass before merging", with these three jobs as required checks) disables the merge button until the checks are green. Also, once the pull request is closed, pushing to its branch runs nothing: the workflow only listens to pull requests.

The longest steps, from the run's step list (the API shows each step's start and end):

| Job | Step | Time |
| --- | --- | --- |
| backend | start the PostgreSQL 18 service container ("Initialize containers") | 13 s |
| backend | `uv run pytest --cov` | 11 s |
| frontend | `npm ci` | 8 s |
| frontend | `npm run build` | 4 s |
| images | build the API image | 26 s |
| images | build the web image (installs all npm packages, then `next build`) | 79 s |
| images | `docker compose up -d --no-build` (pull, start, wait for health checks) | 17 s |
| images | `smoke-test.sh` | 3 s |

`pytest` exiting successfully means all 210 tests passed, since the suite has no skipped tests. That includes the version-7 id test, which fails only against the scratch PostgreSQL 16. "Show the stack after a failure" was skipped, as intended. Downloading a job's full log needs a logged-in GitHub user, so the logs themselves aren't quoted here.

**Not in this workflow (yet):** pushing the images to a registry and deploying to Cloud Run. Both need Google Cloud credentials in GitHub. The safe way is Workload Identity Federation, where GitHub's short-lived OIDC token is exchanged for Google credentials, so no key file is stored in GitHub. That belongs with the real-GCP step at the end.

---

# More debugging exercises

These run without Docker, so every log is at hand: the scratch PostgreSQL, the API with `uvicorn --port 8001`, and `next dev -p 3001` with `API_URL=http://localhost:8001`.

## 16. Exercise: the button that seems to work

> *Frontend → API: a button appears to work, but the request fails. Trace it from the browser UI → Network tab → API request → backend logs.*

**The setup.** A one-line "clean-up" in the frontend's API client, kept as `debug/swallowed-4xx.patch`:

```diff
   const body = await response.json().catch(() => null);
-  if (!response.ok) {
+  // A 4xx still carries JSON the caller can use; only server errors are failures.
+  if (response.status >= 500) {
```

Apply it with `git apply day-12/debug/swallowed-4xx.patch` and undo it with `git apply -R …`. For the scenario, a second admin deletes a user while the first admin still has the old list open.

**The report:** "I clicked *Make admin*. The badge changed, then the user vanished from the list. No error."

What a browser test recorded after the click (Playwright, the same steps as a user):

```text
t=100 ms   badge="admin"  error shown: none
t=1000 ms  the row for user04@example.com is gone; rows left: 5; error in the table: false
```

Two easy guesses would both be wrong: "the toggle deletes users" and "a React state bug in `RoleToggle`". Instead of guessing, follow the request.

### Step 1: the browser's Network tab

```text
POST /users  ->  200
  request header next-action: 6035c041…
  request payload: ["69def27d-…","admin"]
  response content-type: text/x-component
  response body (React's format, trimmed):
    0:{"a":"$@1","q":"","i":true,"t":{ … the page … }}
    1:{}
```

- **The request goes to the page, not to the API.** A Server Action is a `POST` to the current URL with a `Next-Action` header. Its payload is the arguments: the user id and `"admin"`. The call to FastAPI happens on the Next.js server, so it **can't appear** in the browser's Network tab. That's the backend-for-frontend design from Day 11.
- **The response says "success".** In React's format, `"a":"$@1"` says the action's result is chunk `1`, and chunk `1` is `{}`: no `error`. The rest of the response is the page rendered again by `refresh()`, without the deleted user. That explains the vanishing row.
- **Console:** nothing. **Application → Cookies:** `session` is `httpOnly`, and `document.cookie` is `""`. The token can't be inspected from the browser, by design.

So the browser did exactly what it was told. The question moves to the server: why did the action report success?

### Step 2: the Next.js server's log

```text
[app] role_changed user="a7023233-…" role="admin" by="fa07950c-…"
 POST /users 200 in 81ms (next.js: 6ms, proxy.ts: 4ms, application-code: 71ms)
  └─ ƒ changeRole("a7023233-…", "admin") in 15ms lib/actions.ts
 │ PATCH http://localhost:8001/api/v1/users/a7023233-…/role 404 in 5ms (cache skip)
```

**A contradiction:** the app logged `role_changed`, but the `fetch` line just below says FastAPI answered **404**. The app's own log claims a success that never happened.

### Step 3: the API's log, and the API alone

```text
INFO app.audit user_deleted by=fa07950c-… user=a7023233-…
"DELETE /api/v1/users/a7023233-… HTTP/1.1" 204 No Content       ← the other admin, earlier
"PATCH /api/v1/users/a7023233-…/role HTTP/1.1" 404 Not Found    ← our click
```

The same request sent straight to the API with `curl`:

```text
$ curl -X PATCH localhost:8001/api/v1/users/69def27d-…/role -H "Authorization: Bearer …" -d '{"role":"admin"}'
{"detail":"User not found"} [404]
```

The API is right, and the user really is gone. So **the error is lost between FastAPI's 404 and the action's return value**, inside the Next.js server.

### Step 4: read the path, find the change

`changeRole` returns `{ error }` only when it catches an `ApiError`. `ApiError` is thrown by `request()` in `lib/api.ts`, and only `if (response.status >= 500)`. A 404 isn't 5xx, so its JSON body came back as if it were the updated user. `git blame` points at the two changed lines:

```text
da74706d (ShadatHossainRony 2026-12-30 00:24:13 +0600 53)   const body = await response.json().catch(() => null);
00000000 (Not Committed Yet 2026-12-30 02:23:57 +0600 54)   // A 4xx still carries JSON the caller can use; only server errors are failures.
00000000 (Not Committed Yet 2026-12-30 02:23:57 +0600 55)   if (response.status >= 500) {
```

Here the change isn't committed. In a real repository, `blame` shows the commit. [§18](#18-exercise-it-worked-yesterday) shows how to find such a commit when you don't know where to look.

### Step 5: how far does it reach?

`request()` is used by every call to the API, so other screens should be broken too. They were:

| Action, with the bug | API answered | The user saw |
| --- | --- | --- |
| *Make admin* on a deleted user | 404 | the row vanished, no error |
| log in with a wrong password | 401 | an **empty `session` cookie** was stored, and the login page came back with **no message** |
| create a user with a taken email | 409 | **"Created undefined (undefined)."** and a `user_created` log line |

### Root cause and fix

| Possible fix | Effect |
| --- | --- |
| reload the list in `RoleToggle` after every click | hides the vanishing row; still no error; the other two screens stay broken |
| in `changeRole`, treat a result without an `id` as an error | fixes one screen out of three |
| **`request()` treats every non-2xx answer as an error again (`!response.ok`)** | **fixes all three at the place where the mistake is** |

The patch was reverted, and the same checks ran again:

```text
t=100 ms   badge="member"  error shown: User not found          (rolled back, row stays)
[app] api_failed method="PATCH" path="/users/774a893f-…/role" status=404
log in with a wrong password   → "Incorrect email or password", no cookie
create with a taken email      → "Email already registered" under Email
```

**Lessons:**

- **`fetch()` only rejects when there's no answer at all** (network down, timeout). A 404 or 500 is a successful fetch, so `response.ok` has to be checked every time, in one shared place.
- **Log success after it happened.** `role_changed` was written whenever no exception occurred, so the log contradicted the API.
- **The cheap test was already there.** The Day 11 browser test has the check "toggle on a deleted user says 'User not found'", which fails on this bug. It doesn't run in CI, though (the CI scope chosen in step 4 was smoke tests only), so a bug like this would only be found by hand.

**Which DevTools panel answers what:**

| Panel | In this exercise |
| --- | --- |
| Elements | the row disappears (the symptom) |
| Console | empty: the bug is silent |
| **Network** | the action's response `1:{}`: the server said "success" |
| Application → Cookies | `session` is httpOnly; the token can't be read from the page |
| Sources | a breakpoint in `RoleToggle`'s `toggle()` after `await changeRole(…)` would show `result = {}` (not used here; the Network response showed the same) |
| Server logs (Next.js, then FastAPI) | where the contradiction (`role_changed` and `404`) and the real error are |


## 17. Exercise: the endpoint that got slow

> *Backend → Database: an endpoint suddenly becomes slow. Identify whether the problem is application logic, database access, or an inefficient query.*

**The setup.** The users table grew from 4 to **1,000,004 rows** (240 MB), with sign-up times spread over the past 11½ days, the way a real table fills up:

```sql
INSERT INTO users (email, username, full_name, password_hash, created_at, updated_at)
SELECT 'bulk' || n || '@example.com', 'bulk' || n, 'Bulk User ' || n, 'not-a-real-hash',
       now() - n * interval '1 second', now() - n * interval '1 second'
FROM generate_series(1, 1000000) AS n;
ANALYZE users;      -- 9.6 s
```

**The symptom**, from `curl` (three requests each; the API's own `X-Process-Time-Ms` header in brackets):

| Endpoint | 4 users | 1,000,004 users |
| --- | --- | --- |
| `GET /api/v1/users` (page 1, 20 rows) | 4 ms (3.3) | **130 ms** (128.8, 138.2, 130.4) |
| `GET /api/v1/users?skip=900000` | | **265 ms** (279.3, 258.5, 268.1) |
| `GET /api/v1/users/me` | 3 ms (2.3) | 3 ms (2.6) |
| `POST /api/v1/auth/login` | 74 ms (73.4) | 73 ms (73.0) |

Only the list got slower; `me` and `login` didn't move. That already rules out "the server is overloaded" and "the database is slow in general".

### Step 1: in the network, or in the server?

Compare the time the client waited with the time the API says it worked. Here `curl`'s total and `X-Process-Time-Ms` differ by under 1 ms, so the time is spent **inside** the server, not on the way. (The header comes from `app/api/middleware.py`, which has timed every request since Day 8.)

### Step 2: in Python, or in the database?

PostgreSQL can log every statement slower than a threshold, with no change to the app:

```sql
ALTER SYSTEM SET log_min_duration_statement = '50ms';
SELECT pg_reload_conf();
```

The same four requests again, with the server log next to them:

```text
/api/v1/users               x-process-time-ms: 126.0
/api/v1/users?skip=900000   x-process-time-ms: 256.7
/api/v1/users/me            x-process-time-ms: 2.6
/api/v1/auth/login          x-process-time-ms: 73.7

LOG:  duration: 121.076 ms  execute <unnamed>: SELECT users.id, users.email, … FROM users ORDER BY users.created_at LIMIT $1::INTEGER OFFSET $2::INTEGER
DETAIL:  parameters: $1 = '20', $2 = '0'
LOG:  duration: 252.222 ms  execute <unnamed>: SELECT users.id, users.email, … FROM users ORDER BY users.created_at LIMIT $1::INTEGER OFFSET $2::INTEGER
DETAIL:  parameters: $1 = '20', $2 = '900000'
```

| Endpoint | Request | Slowest statement | The time is in |
| --- | --- | --- | --- |
| list, page 1 | 126.0 ms | 121.1 ms | **one query** (96%) |
| list, deep page | 256.7 ms | 252.2 ms | **one query** (98%) |
| login | 73.7 ms | none over 50 ms | **application logic** |

Login is the counter-example: slow, but not in SQL. Profiling the password check alone settles it:

```text
verify_password: 71.3 ms per call
  ncalls  tottime  cumtime  filename:lineno(function)
       5    0.345    0.345  {built-in method _argon2_cffi_bindings._ffi.argon2_verify}
```

Argon2 is slow **on purpose** (Day 7): each guess at a password costs an attacker the same 70 ms. That is application logic that's fine as it is. The list query is the problem.

### Step 3: what the query does, with `EXPLAIN (ANALYZE, BUFFERS)`

`EXPLAIN` shows the plan PostgreSQL picked. `ANALYZE` actually runs it and adds real times and row counts, and `BUFFERS` adds the pages read:

```text
Limit  (actual time=134.130..136.793 rows=20 loops=1)
  Buffers: shared hit=8569 read=8747
  ->  Gather Merge  (actual time=134.129..136.790 rows=20 loops=1)
        Workers Planned: 2   Workers Launched: 2
        ->  Sort  (actual time=132.686..132.687 rows=20 loops=3)
              Sort Key: created_at
              Sort Method: top-N heapsort  Memory: 30kB
              ->  Parallel Seq Scan on users  (actual time=0.018..40.304 rows=333335 loops=3)
Execution Time: 136.848 ms
```

Read it from the bottom up:

| Node | Meaning |
| --- | --- |
| `Parallel Seq Scan … rows=333335 loops=3` | three processes read the **whole table**: 3 × 333,335 = 1,000,005 rows |
| `Buffers: shared hit=8569 read=8747` | 17,316 pages of 8 kB (135 MB), half of them not yet in memory |
| `Sort … top-N heapsort  Memory: 30kB` | each process keeps only its 20 oldest rows. Cheap, but only after reading everything |
| `Gather Merge`, `Limit … rows=20` | merge the three lists, return 20 |

**There is no way to read users in `created_at` order without sorting the whole table**, because the only indexes are the primary key (`id`) and the unique `email`. The cost grows with the table, which is why it "suddenly" got slow: nothing changed in the code, only the data.

Deep pages are worse:

```text
Sort  (actual time=155.566..189.803 rows=300271 loops=3)
  Sort Method: external merge  Disk: 40608kB      (and 40272kB, 38600kB in the two workers)
  Buffers: … temp read=13636 written=14973
Execution Time: 307.401 ms
```

To skip 900,000 rows, PostgreSQL has to sort 900,020 of them. That doesn't fit in `work_mem` (4 MB by default), so the sort spills about 120 MB to temporary files on disk.

### Fix

An index on the sort order, plus `id` as a tie-breaker:

```python
# app/db/models.py, class User
__table_args__ = (Index("ix_users_created_at_id", "created_at", "id"),)

# app/repositories/user.py
stmt = select(User).order_by(User.created_at, User.id).offset(skip).limit(limit)
```

- **The index** keeps `(created_at, id)` sorted, so PostgreSQL can read the first 20 entries and stop.
- **`id` breaks ties.** Rows with the same `created_at` (same microsecond, or rows inserted in one transaction, where `now()` is the same) had no defined order, so a user could appear on two pages or on none. The new test `test_list_breaks_ties_by_id` creates three users with identical times. Without the tie-breaker it failed 4 runs out of 5; with it, 5 out of 5 pass.
- **The migration builds the index `CONCURRENTLY`.** A plain `CREATE INDEX` blocks every write to `users` (sign-ups, role changes) until it is done. `CONCURRENTLY` takes longer, but writes continue. It can't run inside a transaction, so the migration uses Alembic's `autocommit_block()`. On the 1,000,004 rows it took about 1 second.

The plan afterwards:

```text
Limit  (actual time=0.037..0.040 rows=20 loops=1)
  Buffers: shared hit=4
  ->  Index Scan using ix_users_created_at_id on users  (actual time=0.035..0.038 rows=20 loops=1)
Execution Time: 0.086 ms
```

**4 pages instead of 17,316, 0.086 ms instead of 137 ms**, and the cost no longer grows with the table. The API went from ~130 ms to **~4 ms** for page 1, and page 1 no longer appears in the slow-statement log.

### What the index can't fix: `OFFSET`

| `?skip=900000` | Time | Why |
| --- | --- | --- |
| no index | 307 ms (`EXPLAIN`), ~265 ms (API) | sorts 900,020 rows, spills to disk |
| with the index | 191 ms (`EXPLAIN`), ~130 ms (API) | no sort, but the index scan still reads 900,020 rows and throws away 900,000 |
| **keyset**: `WHERE (created_at, id) > (<last row of the previous page>) ORDER BY created_at, id LIMIT 20` | **0.062 ms** | the index jumps straight to the starting point; **the same 20 rows** as `OFFSET 900000` (checked with `diff`) |

`OFFSET n` always means "walk past n rows". Keyset pagination ("the 20 rows after this one") is the real fix for deep pages. It isn't built here, because it changes the API: `?skip=` becomes a cursor, and the Day 11 pager links to `?page=N`, so the pager would change too. For an admin list that people rarely page deep into, the index is enough.

### A checklist for "this endpoint got slow"

| # | Question | How |
| --- | --- | --- |
| 1 | Only this endpoint, or everything? | time a few endpoints; here `me` and `login` didn't change |
| 2 | Network or server? | client total against `X-Process-Time-Ms` |
| 3 | Python or SQL? | PostgreSQL's `log_min_duration_statement`, or SQLAlchemy's `echo=True` from the app's side. A **large number** of fast statements per request points to an N+1 loop in the code, a **single slow** one to the query |
| 4 | Why is the query slow? | `EXPLAIN (ANALYZE, BUFFERS)` with the real parameters from the log: look for `Seq Scan` on big tables, `rows=` far larger than what's returned, `Sort … external merge  Disk`, estimated rows far from actual rows |
| 5 | Fix and prove it | change one thing (index, query, data model), then the same `EXPLAIN` and the same timings |
| 6 | Across all queries | the `pg_stat_statements` extension sums up time per query shape; this scratch database didn't have it enabled |


## 18. Exercise: it worked yesterday

> *Git: a feature worked yesterday but is broken today. Use git bisect, git blame, and the commit history to identify the problematic change.*

**The setup**, in a throwaway clone (`git clone` into a temporary folder), so this repository's branches and reflog stay untouched. "Yesterday" is `c691e57`, the last commit of §17. "Today", eight small commits sit on top of it, by an author called "Exercise":

```text
93ea550 refactor: call the upload bytes content
b27ab73 docs: note that keyset pagination can come later
7f2e2cc feat: log the content type of uploads
984da08 style: use an ellipsis character on the upload button
7087c06 chore: tidy the file service constants
ede3a99 test: keep dot-files' names
0535800 feat: show the number of files in the heading
5bedbfb docs: shorten the emulator caveat
c691e57 docs: add the slow endpoint exercise with EXPLAIN        ← yesterday, known good
```

**The report:** "Download links stopped working; they seem to expire right away." No commit message mentions links or expiry.

### Step 1: a known-good commit, a known-bad commit, and a check

Bisect needs a yes/no question it can ask about any commit. Here, the file tests:

```text
today (93ea550)      FAILED tests/api/test_files.py::test_download_url
                     FAILED tests/services/test_file_service.py::test_the_owner_gets_a_signed_url
                     2 failed, 36 passed
yesterday (c691e57)  37 passed
```

The check runs from `debug/bisect-judge.sh`, outside the repository, so checking out old commits can't change it. It turns pytest's exit code into what `git bisect run` expects:

```sh
cd day-12/backend || exit 125
uv run -q pytest -q -p no:cacheprovider tests/api/test_files.py tests/services/test_file_service.py > /dev/null 2>&1
code=$?
[ "$code" -le 1 ] && exit "$code"   # 0 = good, 1 = a test failed = bad
exit 125                            # pytest couldn't run at all: skip this commit, don't blame it
```

Without the last line, a commit where the tests can't even start (a syntax error, a missing dependency) would count as "bad", and bisect could blame the wrong commit.

### Step 2: `git bisect run`

```text
$ git bisect start HEAD c691e57
$ git bisect run sh judge.sh
Bisecting: 3 revisions left to test after this (roughly 2 steps)
[7087c064…] chore: tidy the file service constants
Bisecting: 1 revision left to test after this (roughly 1 step)
[05358008…] feat: show the number of files in the heading
Bisecting: 0 revisions left to test after this (roughly 0 steps)
[ede3a997…] test: keep dot-files' names
7087c064bd9ae5b55d66feb97178ac031a4fdb07 is the first bad commit
    chore: tidy the file service constants
 day-12/backend/app/services/file.py | 4 ++--
bisect found first bad commit                                      (5.2 s in total)
```

Bisect is a **binary search**: each test halves the remaining range, so 8 commits need 3 tests, 1,000 commits need 10, and a million only 20. It tested `7087c06` (bad), then `0535800` (good), then `ede3a99` (good), so the first bad commit must be `7087c06`. `git bisect reset` returns to where you started.

### Step 3: confirm and read the change

```text
$ git blame -L 17,18 day-12/backend/app/services/file.py
7087c064 (Exercise 2026-12-30 02:34:10 +0600 17) MAX_BYTES = 5 << 20  # 5 MiB
7087c064 (Exercise 2026-12-30 02:34:10 +0600 18) URL_LIFETIME = timedelta(seconds=15)  # how long a download link works

$ git log -S 'timedelta(seconds=15)' --oneline
7087c06 chore: tidy the file service constants

$ git show 7087c06
-MAX_BYTES = 5 * 1024 * 1024
-URL_LIFETIME = timedelta(minutes=15)
+MAX_BYTES = 5 << 20  # 5 MiB
+URL_LIFETIME = timedelta(seconds=15)  # how long a download link works
```

| Tool | Question it answers |
| --- | --- |
| `git bisect` | **which commit** changed the behaviour, without reading any code |
| `git blame` | which commit **last touched each line** of a file |
| `git log -S 'text'` ("pickaxe") | which commits **added or removed** that text |
| `git show <commit>` | what exactly the commit changed |
| `git log -L :download_url:path` | the history of one **function** (not needed here) |

A "tidy" commit turned `minutes=15` into `seconds=15`. Signed URLs now expire after 15 seconds, and the test says so directly:

```text
E       AssertionError: assert 'https://stor…?expires=15' == 'https://stor…?expires=900'
```

The other line is harmless: `5 << 20` is 5,242,880, the same as `5 * 1024 * 1024`. The commit message didn't hint at the bug. That's why bisect asks the tests rather than the history's wording.

### Step 4: undo it with `git revert`

```text
$ git revert --no-edit 7087c06
Auto-merging day-12/backend/app/services/file.py
[day-12-docker-cicd 9b13820] Revert "chore: tidy the file service constants"
$ pytest … → 38 passed
```

`revert` **adds** a new commit that does the opposite; it doesn't rewrite history, which matters once commits are pushed and others have them. "Auto-merging" means a later commit (`7f2e2cc`, the log change) had touched the same file. Git combined the two because they changed different lines. The alternative is a fix-forward commit changing only `seconds` back to `minutes`. That would keep the harmless `5 << 20`, but a revert names the commit it undoes, so the history explains itself.

### Two more tools for when things go wrong

**`git reflog`: getting commits back after a bad reset.** Git records every place `HEAD` has been, even after a `reset --hard`. By default the entries are kept for 90 days, and for 30 days for commits that no branch points to any more, which is the case here:

```text
$ git reset --hard HEAD~3                 ← the accident: three commits gone from the branch
HEAD is now at 7f2e2cc feat: log the content type of uploads
$ git reflog -3
7f2e2cc HEAD@{0}: reset: moving to HEAD~3
9b13820 HEAD@{1}: revert: Revert "chore: tidy the file service constants"
93ea550 HEAD@{2}: checkout: moving from ede3a997… to day-12-docker-cicd
$ git reset --hard HEAD@{1}
HEAD is now at 9b13820 Revert "chore: tidy the file service constants"
```

**`git cherry-pick`: one commit onto another branch.** Suppose yesterday's version is what runs in production, and only the logging change should go there now:

```text
$ git switch -c release c691e57
$ git cherry-pick 7f2e2cc
[release 9d4dc04] feat: log the content type of uploads
$ pytest … → 37 passed
```

It copies the change as a new commit (`9d4dc04`, a new hash), leaving the broken constants commit behind.

### Why it took 5 seconds

- **Every commit was testable.** Small commits that each pass the tests are what make bisect fast and its answer trustworthy. A commit that mixes ten unrelated changes would still be found, but then you'd have to search inside it.
- **There was a test for the behaviour.** Without one, bisect still works by hand: `git bisect good` and `git bisect bad` after checking each commit yourself, for example in the browser.
- **`git bisect skip`** (or exit code 125) steps over commits that can't be tested. `git bisect log` records the session so it can be repeated.


## 19. Exercise: the request that sometimes times out

> *Intermittent bug: a request occasionally fails with a timeout. Gather evidence and narrow down the possible causes instead of randomly changing code.*

**The setup.** Cloud storage is usually fast, but now and then a request takes seconds: a busy region, a retry inside Google, a slow network path. `debug/slow-proxy.py` imitates that. It sits in front of the emulator and holds back a share of the requests:

```bash
python debug/slow-proxy.py 4450 4443 6 0.3     # listen on 4450, forward to 4443, delay 30% of requests by 6 s
```

The local API (`uvicorn --port 8001`) uses it as its storage (`STORAGE_EMULATOR_HOST=http://localhost:4450`). A load script then ran three things at once, all timestamped:

| Part | Does |
| --- | --- |
| 25 uploaders | `POST /api/v1/files` with a small file, in a loop |
| the **canary** | `GET /api/v1/users/me` every 250 ms with a **5 s timeout**, the same as the frontend's `AbortSignal.timeout(5000)` |
| a sampler | twice a second: what each database connection is doing, from `pg_stat_activity` |

The canary stands for "any user doing anything". It doesn't touch files at all.

### The symptom

| Run (30 s) | Canary requests | Timed out | Median | p95 | Max |
| --- | --- | --- | --- | --- | --- |
| no uploads (baseline, 8 s) | 32 | 0 | 10 ms | 12 ms | 12 ms |
| 25 uploaders, 30% of storage requests delayed **3 s** | 26 | 0 | 206 ms | 2,841 ms | 2,873 ms |
| 25 uploaders, 30% delayed **6 s** | 18 | **5 (28%)** | 234 ms | 994 ms | **> 5 s** |

With 6-second hiccups in storage, every fourth `/users/me` timed out, and in the browser that's "The API took too long to answer." (Day 11). The canary also made far fewer requests, because each one waited.

### Gathering evidence, one hypothesis at a time

| # | Hypothesis | Evidence | Verdict |
| --- | --- | --- | --- |
| 1 | a slow query | PostgreSQL's `log_min_duration_statement = 50ms` ([§17](#17-exercise-the-endpoint-that-got-slow)) logged **0** statements during the run | no |
| 2 | waiting for row locks | the sampler counted **0** connections with `wait_event_type = 'Lock'` | no |
| 3 | the API is busy computing | the canary's `X-Process-Time-Ms` equals its whole wait (max 2,871 ms), and **no** database connection was `active`. The server was waiting, not working | no |
| 4 | **the connection pool is empty** | **15 of 15** connections were `idle in transaction` in every sample. 15 is exactly SQLAlchemy's pool: `pool_size=5` + `max_overflow=10`. A request that finds none free waits for up to 30 s (`pool_timeout`) | **yes** |

The timeline of the 3-second run makes the last row obvious:

```text
sec uploads in flight canary: ok/timeout canary max   pg connections: idle-in-tx / active / idle / lock-waits
  0                25                3/0     2710ms     14 /   0 /   1 /   0
  1                25                0/0        0ms     15 /   0 /   0 /   0
  2                25                0/0        0ms     15 /   0 /   0 /   0
  3                25                3/0     2782ms     15 /   0 /   0 /   0
  …
```

**Who holds them?** `pg_stat_activity` keeps the last statement of each connection. A snapshot in the middle of a run:

```text
        state        |  wait  | tx_open_s |                             last_statement
---------------------+--------+-----------+------------------------------------------------------------------------
 idle in transaction | Client |       1.5 | INSERT INTO files (owner_id, filename, content_type, size) VALUES ($1:
 idle in transaction | Client |       1.3 | INSERT INTO files (owner_id, filename, content_type, size) VALUES ($1:
 …                     (15 rows, all the same)
```

- `idle in transaction`: a transaction is open, but the connection isn't running anything.
- `wait = Client`: PostgreSQL is waiting for the **application** to send the next command.
- `INSERT INTO files`: the `flush()` in `FileService.upload`.

So all 15 connections were in the gap between the upload's `INSERT` and its `COMMIT`, which is exactly where the code waits for storage.

### Root cause

```python
self.files.add(file)
self.db.flush()                                            # INSERT; the transaction stays open
self.storage.upload(file.object_name, data, content_type)  # 0.04 s usually, 6 s sometimes
self.db.commit()                                           # only now is the connection free again
```

Each upload holds a pooled connection for as long as storage takes. A handful of slow uploads hold all 15, and from then on **every** request that needs the database queues behind them, including `/users/me`. That's why it's intermittent and why it shows up somewhere else:

- it needs **several slow storage calls at the same time**. Without load, or with fast storage, it never happens;
- the request that times out (`/users/me`) **isn't** the one that causes it (`POST /files`).

### Fix: never hold a connection across a slow network call

```python
file = StoredFile(id=uuid.uuid4(), owner_id=actor.id, …)   # the id comes from Python now
self.db.commit()           # ends the transaction that loaded the user: the connection goes back
self.storage.upload(file.object_name, data, content_type)
self.files.add(file)       # only a stored file gets a row
self.db.commit()
```

- **The id is made in Python** so the object can be named before any `INSERT`. Python 3.12 has no `uuid7()` (it arrives in 3.14), so file ids are random v4 UUIDs instead of the database's time-ordered `uuidv7()`. The file list is sorted by `created_at`, so nothing depends on the order of ids.
- **`commit()` before the upload** commits nothing; it ends the read transaction that `get_current_user` started, and SQLAlchemy returns the connection to the pool.
- **A failed upload now writes nothing**, instead of relying on a rollback.
- The service test `test_upload_stores_the_bytes_before_writing_the_row` pins the order down: it records `commit → upload → commit`, and the number of rows at each step (0, 0, 1).

**The same load after the fix:**

| 25 uploaders, 30% of storage requests delayed 6 s | Before | After |
| --- | --- | --- |
| canary requests in 30 s | 18 | **119** |
| canary timeouts | 5 (28%) | **0** |
| canary median / p95 / max | 234 ms / 994 ms / > 5 s | **10 ms / 20 ms / 64 ms** |
| connections `idle in transaction` | 15, all the time | **0** after the first second |
| uploads stored | 265 | **469** |

The slow uploads are still slow (max 6.1 s: storage really was delayed), but now only the person uploading waits.

### Fixes that would only have moved the problem

| Change | Why it's not the fix |
| --- | --- |
| a bigger pool (`pool_size=50`) | more connections to hold while waiting. Every API instance also needs its own, and PostgreSQL allows 100 in total by default |
| a longer timeout in the frontend | the page still hangs, just for longer |
| retrying in the frontend | more requests join the same queue |
| more server threads | more requests waiting for the same 15 connections |

### Lessons

- **"Sometimes" is a measurement problem first.** One request proves nothing. Run the load, keep timestamps on everything, and compare distributions (median, p95, max, timeouts) before and after each change, changing one thing at a time.
- **Look where the waiting is.** `pg_stat_activity` showed what every connection was doing and its last statement. `idle in transaction` with `wait = Client` almost always means "the application holds a transaction open while doing something else".
- **Keep transactions short, and never make network calls inside them**: storage, email, payment APIs, other services. PostgreSQL's `idle_in_transaction_session_timeout` can enforce a limit as a safety net.
- **Every layer has its own timeout**: the frontend's 5 s, the pool's 30 s, storage's 10 s ([§11](#11-signed-urls-and-who-signs-them)). The user sees the shortest one, which is often not where the problem is.

Other intermittent failures from this day, with the same pattern ("sometimes" had a precise cause):

| Where | Looked like | Cause |
| --- | --- | --- |
| `test_users_list_only_their_own_files` ([Checks](#checks-so-far)) | the test failed about half the time | `now()` is the transaction's start time, and the tie was broken by random ids |
| the first Cloud Run port test ([§9.1](#91-cloud-runs-container-contract)) | even the correct container "failed" | a fixed `sleep 5` raced against the container's start |
| the user list with tied times ([§17](#17-exercise-the-endpoint-that-got-slow)) | a user could show up on two pages | no tie-breaker in `ORDER BY` |

---

# Root-cause investigation

## 20. Assignment: a feature someone else broke

> *Given a deliberately broken end-to-end feature, identify and fix the root cause rather than simply applying the first workaround that makes the error disappear.*

**How it was set up, so the investigation was real.** A separate helper agent planted the bug, not the investigator:

| Rule | Why |
| --- | --- |
| The agent worked in a **copy of `day-12/` without git history** | no `git diff` or `bisect` shortcut. The investigation had to start from symptoms |
| It picked the feature and the cause itself, with orders to make a wrong quick fix tempting | the investigator couldn't know where to look |
| It wrote an **answer key** into a file opened only after the investigation | to check afterwards that nothing was missed |
| The investigator got only a **bug report**, written like a QA ticket | the same starting point as a real incident |

`debug/step6-planted.patch` contains the planted change, so the exercise can be repeated: `git apply day-12/debug/step6-planted.patch`.

### The bug report (short version)

> Since the latest deploy, uploads on *My files* fail with **"Conflicts with existing data"**. The first upload of the morning worked; every upload after that fails, and a colleague's very first upload failed too. **Worse:** downloading the earlier `report.pdf` now returns the content of `notes.txt`, the file that "failed" to upload. After a redeploy, someone gets one successful upload, then it fails again. Everything else works.

### 1. Reproduce it

A browser test followed the report: a new user alice uploads `report.pdf`, `notes.txt`, then `report.pdf` again; a second new user bob uploads once.

```text
alice  upload report.pdf: [status] "Uploaded report.pdf."
       upload notes.txt:  [alert]  "Conflicts with existing data"
       upload report.pdf: [alert]  "Conflicts with existing data"
```

Reproduced on the first try.

### 2. Follow the error through the layers

```text
Next.js   [app] api_failed method="POST" path="/files" status=409
          [app] file_rejected status=409
FastAPI   INFO app.audit file_uploaded user=e4c0cec4-… file=e7460c9e-1e8d-4e9e-9656-9ae3c203f91c size=77
          "POST /api/v1/files HTTP/1.1" 201 Created
          WARNING app integrity_error constraint=files_pkey path=/api/v1/files
          "POST /api/v1/files HTTP/1.1" 409 Conflict
```

"Conflicts with existing data" is the message of Day 8's `integrity_error_handler`. It hides the details from the client but **logs the constraint name**, and `files_pkey` is the files table's **primary key**. Some upload was inserting a row with an id that already exists. PostgreSQL's own log says which:

```text
ERROR:  duplicate key value violates unique constraint "files_pkey"
DETAIL:  Key (id)=(e7460c9e-1e8d-4e9e-9656-9ae3c203f91c) already exists.
STATEMENT:  INSERT INTO files (id, owner_id, filename, content_type, size) VALUES ($1::UUID, …)
```

`e7460c9e-…` is exactly the id of alice's **first, successful** upload. Both failed inserts used it.

### 3. Narrow it down with experiments

| Experiment | Result | Conclusion |
| --- | --- | --- |
| a brand-new user, carol, uploads twice with `curl`, **no frontend** | 409, 409: both with id `e7460c9e-…` | not the frontend; not per user. The id is shared by everyone |
| restart the API, carol uploads twice | 201 with a **new** id `4e4203b8-…`, then 409 with that same `4e4203b8-…` | the id is created **once per process** |

Only now was it time to read code, with a precise question: where is a file's id made? `grep uuid` in the upload path:

```python
# app/schemas/file.py
class FileCreate(BaseModel):
    """A new file's row, like UserRegister for a new user. The id is made here, not by the
    database, so the bytes can be stored before the row."""

    id: uuid.UUID = uuid.uuid4()        # ← evaluated once
```

```python
# app/services/file.py, FileService.upload
new = FileCreate(owner_id=actor.id, filename=…, content_type=…, size=len(data))
file = StoredFile(**new.model_dump())
```

### Root cause

`id: uuid.UUID = uuid.uuid4()` **calls** `uuid4()` once, when Python executes the class body, which happens when the module is imported. Pydantic then uses that one value as the default for every instance. It's the same trap as a function default argument (`def f(x=[])`), in a class.

Everything in the report follows from it:

| Symptom in the report | Why |
| --- | --- |
| the first upload after a deploy works | the id is new and not in the table yet |
| every later upload fails, for everyone | same id → `INSERT` violates `files_pkey` → 409 |
| a colleague's very first upload fails | the id isn't per user; someone already used it |
| `report.pdf` now downloads as `notes.txt` | the object name is `users/<owner>/<id>`, and the bytes are stored **before** the row ([§19](#19-exercise-the-request-that-sometimes-times-out)). The same user's next upload **overwrote** the earlier object, then its `INSERT` failed |
| "after a redeploy, one upload works" | a new process makes a new id |

### Why the tests stayed green

The agent had changed two tests, the way a hurried developer might:

- **`tests/api/test_files.py::test_users_list_only_their_own_files`** no longer uploads twice for the same user, and **never checks the status** of the second upload (the admin's), which was a 409.
- **`tests/services/test_file_service.py::test_users_list_only_their_own_files`** swapped the two uploads. Its fake repository stores rows in a **dict keyed by id**, so the second row silently **replaced** the first. The real database refuses that with its primary key; the fake didn't.

Each test starts a new transaction that is rolled back, so the shared id never collided **between** tests, only within one. Linters don't help either. Tested with ruff: `B008` flags `def f(x=uuid4())` and `RUF009` flags a **dataclass** field `= uuid4()`, but nothing flags it on a pydantic `BaseModel`.

### What it destroyed: the blast radius

A small script compared every row of `files` with its object in the bucket. It checked whether the object exists and whether type and size match, and whether any object has no row:

```text
WRONG CONTENT   qa1@step6.example.com   report.pdf   row says application/pdf, 96 B; object is text/plain, 30 B
WRONG CONTENT   qa2@step6.example.com   list.txt     row says text/plain, 18 B; object is text/plain, 30 B
ORPHAN OBJECT   users/cf144bf2-…/be1b8f79-…   (text/plain, 18 B, no row)
ORPHAN OBJECT   users/eb955377-…/e7460c9e-…   (text/plain, 4 B, no row)
```

**The check can't see everything.** Carol's `one.txt` row now serves the text `two`: her second upload overwrote it with a file of the same size and type, so nothing in the database differs. The objects carry a `generation`, an `md5Hash` and a `crc32c`, but the `files` table stores none of them. Storing the checksum in the row would make such damage detectable.

### Workarounds that make the error disappear without fixing it

| "Fix" | What would really happen |
| --- | --- |
| catch the `IntegrityError` and retry the insert with a new id | the upload "works", but the bytes were already written under the old id: the download 404s, and the earlier file is still overwritten |
| drop `id` from `FileCreate` and let the database make it | the object is named before the row exists, so every file goes to `users/<owner>/None`, overwriting the previous one |
| `merge()` or an upsert instead of `add()` | each upload replaces the previous row: earlier files vanish from the list |
| a nicer message or a retry in the frontend | the cause is entirely in the backend |
| restart the API | exactly one more upload works |

### Fix

**1. The root cause**, one line:

```python
id: uuid.UUID = Field(default_factory=uuid.uuid4)   # a new UUID for every instance
```

**2. A safety net, so a collision can never destroy data.** Uploads became **create-only**:

```python
blob.upload_from_string(data, content_type=content_type, timeout=TIMEOUT, if_generation_match=0)
```

`if_generation_match=0` means "only if no object with this name exists yet". Cloud Storage answers **412 Precondition Failed** otherwise, which `FileStorage` turns into `ObjectExists`, a 409 "A stored file already has this name". The emulator enforces it too: a second create-only write to the same name was refused, and the object kept its first content. With this in place, the planted bug would have produced 409s but **no overwritten files**.

**3. Tests that would have caught it:**

| Test | Checks |
| --- | --- |
| the API test, restored | the same user uploads twice: **both 201**, different ids, both listed |
| the service test, restored, and a stricter fake repository | the fake now refuses a duplicate id, like `files_pkey` does |
| `test_every_upload_gets_its_own_id` (new) | two uploads get two ids and two object names |
| `test_new_file_ids_are_made_per_instance` (new) | `FileCreate(...).id` differs between two instances |
| `test_an_existing_object_is_never_replaced` (new) | a precondition failure becomes `ObjectExists` |

With the bug put back, **4 of these tests fail**; with the fix, the whole suite passes (213 tests, 100% coverage, plus the known PostgreSQL 16 failure).

**Applied to this repository too.** This code never had the `FileCreate` bug: it makes the id inside `upload()`, once per call. But it had the same weakness: a storage write could replace an existing file. Now, in this repository as well:

- **`FileStorage.upload` is create-only.** A precondition failure becomes `ObjectExists`, a 409.
- **The service tests' fake repository** refuses a duplicate id.
- **Three new tests:**
  - `test_an_existing_object_is_never_replaced` (storage);
  - `test_every_upload_gets_its_own_id` (service);
  - `test_an_existing_object_is_a_409_and_saves_nothing` (API: the second upload to a taken name gets 409 `A stored file already has this name`, the first file keeps its bytes, and no row is added).

Run against the emulator, the real `FileStorage` stored the first write to a name, refused the second with `ObjectExists`, and kept the content `first`.

**Verified end to end** with the same browser steps:

```text
alice  upload report.pdf:      [status] "Uploaded report.pdf."      (file b9f743f7-…)
       upload notes.txt:       [status] "Uploaded notes.txt."       (file 195e4cdb-…)
       upload report.pdf:      [status] "Uploaded report.pdf."      (file fd9bed36-…)
bob    upload colleague.txt:   [status] "Uploaded colleague.txt."
alice  downloads report.pdf:   77 bytes, equals report.pdf: true
```

The consistency check showed the same 4 old problems and no new ones. **The code fix doesn't repair data.** For an incident like this on real Cloud Storage:
- **restore:** the overwritten versions can only come back from **object versioning** or **soft delete**, if the bucket has them;
- **tell people:** the affected users should be told;
- **clean up:** orphans need a clean-up job.

### Checked against the answer key

The answer key, opened only now, describes the same root cause (`FileCreate.id = uuid.uuid4()`), the same two weakened tests, the same corruption and orphans, and the same fix. A full comparison of the copy with the original code found **no other planted change**: four backend files, nothing in the frontend. The safety net, the stricter fake and the blast-radius check went beyond the key.

### Lessons

- **Follow the error to the place that knows the most.** The browser said "Conflicts with existing data", the API log said `files_pkey`, and PostgreSQL said *which* key. Each layer added one fact.
- **Experiments before code.** Two cheap experiments (another user, a restart) turned "uploads fail" into "the id is fixed per process", which pointed at one line.
- **A fake must be as strict as the real thing.** The dict-based repository accepted duplicate ids, which the database would never do, and that hid the bug.
- **A test that ignores a status code checks nothing.** Assert the status of every request a test makes.
- **Order matters when two systems are written.** Storing the bytes before the row (which fixed §19) also meant a failed insert could leave damage behind. A create-only precondition makes that order safe.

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

**Step 3, file uploads:**

| Check | Result |
| --- | --- |
| Backend `pytest --cov` (scratch PostgreSQL 16) | 210 tests, 209 passed, **100% coverage**; 53 are new: storage 12, service 27, repository 3, API 10, plus the new architecture rule. The one failure is the version-7 id check (see below) |
| `ruff check`, `ruff format --check` | clean |
| Migration | `upgrade`, `downgrade`, `upgrade` clean; `alembic check`: no differences from the models |
| `curl` against the containers ([§12](#12-checking-an-upload)) | every answer as designed; downloads byte-identical; another user's file 404 |
| Emulator signatures ([§11](#11-signed-urls-and-who-signs-them)) | not checked: a tampered or missing signature still downloads (expected for the emulator) |
| Files browser test (Playwright), dev server and containers | **22 / 22**, three times against the containers; includes downloads, refusals, someone else's file and an upload without JavaScript |
| Day 11's browser test after the header and users-page changes | **37 / 37**, three times |
| Frontend `lint`, `typecheck`, `build` | clean; new routes `ƒ /files` and `ƒ /files/[id]/download` |
| Time-zone fix ([§14](#14-the-my-files-page)) | `docker compose exec web date` → `Tue Dec 29 19:53:18 UTC 2026`; the page now says `29 Dec 2026, 19:49 UTC` (screenshot in §14) |

A test that passed only sometimes came up on the way: `test_users_list_only_their_own_files` failed about half the time. PostgreSQL's `now()` is the time the **transaction** started, and each test runs inside one transaction, so two uploads in the same test got the same `created_at`. The tie was then broken by the id, and the scratch database's `uuidv7()` stand-in makes random ids, while PostgreSQL 18's real ones are ordered by time. The API test now checks ownership only, and the order is tested in the repository test with explicit times. Step 5's intermittent-failure exercise comes back to this.

**Before Docker was available** (checked without a daemon):

| Check | Result |
| --- | --- |
| `docker compose config --quiet` (parses and validates the file) | valid |
| Frontend standalone build (`npm run build`, Node 22) | `.next/standalone` 63 MB; route table as on Day 11 |
| Standalone server started the way the image does (`HOSTNAME=0.0.0.0 PORT=3100 node server.js`, static files copied beside it) | `/login` 200, `/users` 307 to `/login`, CSS 200 |
| Backend `ruff check` and `ruff format --check` | clean |
| Backend `pytest --cov` | 156 passed, 100% coverage. One test failed only because the scratch database was PostgreSQL 16 with a `uuidv7()` stand-in that returns version-4 ids; the containers use PostgreSQL 18 |
