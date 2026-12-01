# Complete Internship

This repository holds my internship work. Each day's tasks are recorded here, and it ends with the final internship project.

- **OS:** Ubuntu 24.04.5 LTS (x86_64)
- **Shell:** bash

---

## Day 1: Development Environment Setup

**Objective:** Learn the team's development workflow and set up a local development environment for the upcoming tasks.

### Day 1 checklist

| # | Task | Status |
|---|------|--------|
| 1 | Learn the workflow (SDLC, Agile, tickets, ownership, team culture) | ⏳ Notes to be added |
| 2 | VS Code | ✅ 1.148.0 |
| 3 | Python + uv (pinned version) | ✅ Python 3.12.3, uv 0.12.3 |
| 4 | Node.js + pnpm | ✅ Node v20.20.2, pnpm 12.3.4 |
| 5 | Docker (Engine; see note below) | ✅ Docker 29.9.3, Compose v5.7.0 |
| 6 | Git, with name and email configured | ✅ 2.43.0 |
| 7 | DBeaver (PostgreSQL client) | ✅ Community Edition 25.3.3 |
| 8 | FastAPI (set up through uv) | 📄 Steps documented below |
| 9 | Git repo, branch, README, Conventional Commit, PR | 🔄 In progress |

---

### 1. Installed tools and versions

| Tool | Version | Install method |
|------|---------|----------------|
| VS Code | 1.148.0 | snap (classic) |
| Python | 3.12.3 | Ubuntu system Python (preinstalled) |
| uv | **0.12.3 (pinned)** | Astral standalone installer |
| Node.js | v20.20.2 (default), v22.23.5 also installed | nvm 0.39.7 |
| npm | 10.8.2 | ships with Node.js |
| pnpm | 12.3.4 | `npm install -g pnpm` |
| Docker Engine | 29.9.3 | Docker's official apt repository (`docker-ce`) |
| Docker Compose | v5.7.0 | `docker-compose-plugin` (apt) |
| Git | 2.43.0 | Ubuntu apt |
| DBeaver CE | 25.3.3 | `.deb` package |

---

### 2. Setup steps

#### 2.1 VS Code

VS Code is installed from the Snap Store. It needs `--classic` confinement.

```bash
sudo snap install code --classic
```

Verify:

```bash
code --version      # 1.148.0
```

#### 2.2 Python

Ubuntu 24.04 ships with Python 3.12, so nothing extra was installed.

```bash
python3 --version   # Python 3.12.3
```

> uv can also download and manage other Python versions for each project (see [uv notes](#notes-uv)), so the system Python does not have to be changed.

#### 2.3 uv (pinned version)

The task requires a **pinned** uv version, not "latest". The version number goes in the installer URL:

```bash
curl -LsSf https://astral.sh/uv/0.12.3/install.sh | sh
```

The installer puts `uv` and `uvx` in `~/.local/bin`. Restart the shell, or reload the profile, so that the directory is on `PATH`.

Verify:

```bash
uv --version        # uv 0.12.3
```

> Do not run `uv self update` without a reason. It moves uv to the newest release and breaks the pin. To change versions on purpose, rerun the installer with the new version in the URL and update this README.

#### 2.4 Node.js (via nvm) and pnpm

nvm (Node Version Manager) lets several Node.js versions be installed side by side.

1. Install nvm 0.39.7:

   ```bash
   curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash
   source ~/.bashrc
   ```

2. Install Node.js and make v20 the default:

   ```bash
   nvm install 20
   nvm install 22          # optional; also installed on this machine
   nvm alias default 20
   ```

3. Install pnpm globally with npm:

   ```bash
   npm install -g pnpm
   ```

Verify:

```bash
node --version      # v20.20.2
npm --version       # 10.8.2
pnpm --version      # 12.3.4
```

#### 2.5 Docker Engine

> **Differs from the task PDF.** The PDF asks for *Docker Desktop*. This machine runs **Docker Engine** (`docker-ce`) from Docker's official apt repository. It provides the same `docker` and `docker compose` CLI and runs natively on Linux.

1. Add Docker's apt repository and its GPG key:

   ```bash
   sudo apt-get update
   sudo apt-get install -y ca-certificates curl
   sudo install -m 0755 -d /etc/apt/keyrings
   sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
   sudo chmod a+r /etc/apt/keyrings/docker.asc
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
   https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
     | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
   sudo apt-get update
   ```

2. Install the Engine, the CLI, containerd, and the Buildx and Compose plugins:

   ```bash
   sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
     docker-buildx-plugin docker-compose-plugin
   ```

3. Verify that it is installed and running:

   ```bash
   docker --version                 # Docker version 29.9.3
   docker compose version           # Docker Compose version v5.7.0
   systemctl is-active docker       # active
   sudo docker run --rm hello-world
   ```

> **Note:** My user is not in the `docker` group, so Docker commands need `sudo`.

#### 2.6 Git

Git comes from Ubuntu's apt repository:

```bash
sudo apt install git
git --version       # git version 2.43.0
```

Set the name and email that go on commits (one-time setup):

```bash
git config --global user.name  "ShadatHossainRony"
git config --global user.email "<your-email>"
git config --list --show-origin  # check where each setting comes from
```

#### 2.7 DBeaver (PostgreSQL client)

DBeaver Community Edition was installed from the `.deb` package on the DBeaver download page:

```bash
sudo apt install ./dbeaver-ce_25.3.3_amd64.deb
```

Verify:

```bash
dbeaver --version   # DBeaver 25.3.3
```

To connect to PostgreSQL, open **Database → New Database Connection → PostgreSQL** and enter the host, port (default `5432`), database, user and password. DBeaver offers to download the JDBC driver the first time.

#### 2.8 FastAPI (through uv)

FastAPI is installed **per project** with uv, not system-wide. Each project then has its own `.venv` and a lockfile (`uv.lock`), so the setup is reproducible.

```bash
uv init my-api               # create a new project
cd my-api
uv add "fastapi[standard]"   # adds FastAPI + uvicorn + the fastapi CLI, writes uv.lock
```

Create `main.py`:

```python
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def read_root():
    return {"message": "Hello, World"}
```

Run the development server:

```bash
uv run fastapi dev main.py
```

Then open <http://127.0.0.1:8000> for the endpoint and <http://127.0.0.1:8000/docs> for the interactive API docs.

> An older FastAPI (0.101.0) from the Ubuntu package `python3-fastapi` is also on this machine. It belongs to the system Python. The uv-based project setup above does not use it.

---

### 3. Practical assignment: Git and README

Steps for the Day 1 Git exercise:

```bash
git init -b main                          # 1. new repo whose default branch is main
git switch -c docs/day-1-setup            # 2. working branch
# 3. write/update README.md
git add README.md
git commit -m "docs: add day-1 environment setup README"   # 4. Conventional Commit
git remote add origin <repository-url>    # 5. connect to GitHub
git push -u origin docs/day-1-setup       # 6. push the branch
# 7. open a Pull Request: docs/day-1-setup → main
```

---

### 4. Notes from the reference resources

#### Pro Git: Chapters 1–3

Source: <https://git-scm.com/book/en/v2>

**Chapter 1: Getting Started**

- Git is a *distributed* version control system. Every clone holds the full history, so every clone is also a backup.
- Git stores **snapshots** of the whole project, not lists of file differences. A file that did not change is stored as a link to its earlier version.
- Almost every operation is local. All content is checksummed with SHA-1 (a 40-character hex hash).
- A file is in one of three states: **modified**, **staged**, or **committed**.
- A project has three sections:
  - **working tree**: the files you edit
  - **staging area (index)**: what the next commit will contain
  - **`.git` directory**: the object database and metadata
- Config has three levels: `--system`, `--global` (`~/.gitconfig`) and `--local` (`.git/config`). A later level overrides an earlier one.
- First-time setup: `user.name`, `user.email`, `core.editor`, and `init.defaultBranch main` (Git 2.28+).

**Chapter 2: Git Basics**

- `git init` creates a repository. `git clone <url>` copies one, with its full history.
- `git status` (`-s` for short form), then `git add <file>` to stage. If you edit a file after staging it, add it again.
- `.gitignore` patterns: globs, `/` at the start anchors to the current directory, `/` at the end means a directory, `!` negates, `**` matches nested directories.
- `git diff` shows unstaged changes. `git diff --staged` shows what is staged.
- Commit with `git commit -m "msg"`. `git commit -a` also stages tracked files, but not new ones.
- `git rm --cached <file>` stops tracking a file but leaves it on disk. `git mv` renames a file.
- `git log` options: `--oneline`, `--graph`, `--stat`, `-p`, `--since`, `--author`, `--grep`, and `-S <string>`.
- Undo:
  - `git commit --amend` (only for commits that have not been pushed)
  - `git restore --staged <file>` to unstage
  - `git restore <file>` to throw away local edits (they cannot be recovered)
- Remotes: `git remote -v`, `git fetch` (downloads only), `git pull` (fetch + merge), `git push origin <branch>`.
- Tags: lightweight (`git tag v1.0`) or annotated (`git tag -a v1.0 -m "..."`). Tags are not pushed by default; use `git push origin --tags`.
- Aliases, for example: `git config --global alias.st status`.

**Chapter 3: Git Branching**

- A branch is a light, movable **pointer to a commit**. **HEAD** points to the branch you are on.
- `git switch -c <name>` (or `git checkout -b <name>`) creates a branch and switches to it.
- A merge is either a **fast-forward**, when history is linear, or a **three-way merge commit**, when the branches have diverged.
- Merge conflicts show `<<<<<<<`, `=======` and `>>>>>>>` markers. Edit the file, `git add` it, then `git commit`.
- `git branch -d` deletes a merged branch. `-D` forces the delete. `--merged` and `--no-merged` filter the list.
- Workflows: long-running branches (`main`, `develop`) and short-lived **topic branches**, one per feature or fix.
- Remote-tracking branches (`origin/main`) are read-only bookmarks. `git branch -vv` shows how far ahead or behind each branch is.
- **Rebase** replays your commits on top of another branch to give a linear history.
- Golden rule, quoted from the book: *"Do not rebase commits that exist outside your repository and that people may have based work on."*

#### Conventional Commits v1.0.0

Source: <https://www.conventionalcommits.org/en/v1.0.0/>

- Format:

  ```
  <type>[optional scope]: <description>

  [optional body]

  [optional footer(s)]
  ```

- `fix:` is a bug fix and maps to a **PATCH** release. `feat:` is a new feature and maps to a **MINOR** release.
- A **breaking change**, written as `!` before the colon or as a `BREAKING CHANGE:` footer, maps to a **MAJOR** release. Any type can carry one.
- Other common types: `docs`, `build`, `chore`, `ci`, `style`, `refactor`, `perf`, `test`.
- A scope goes in parentheses: `feat(api): ...`.
- Footers look like git trailers: `Refs: #123`, `Reviewed-by: Name`.
- Benefits: changelogs and version bumps can be automated, and history is easier to read.
- Examples:
  - `docs: correct spelling of CHANGELOG`
  - `feat(lang): add Polish language`
  - `feat(api)!: send an email to the customer when a product is shipped`

<a id="notes-uv"></a>

#### uv

Source: <https://docs.astral.sh/uv/>

- uv is a very fast Python package and project manager from Astral, written in Rust. It replaces pip, pip-tools, pipx, poetry, pyenv, virtualenv, and others.
- **Pinned install:** `curl -LsSf https://astral.sh/uv/<version>/install.sh | sh`
- Projects:
  - `uv init` creates a project
  - `uv add <pkg>` adds a dependency and creates `.venv`
  - `uv run <cmd>` runs a command in the project environment
  - `uv lock` writes `uv.lock`
  - `uv sync` installs exactly what the lockfile says
- Python versions:
  - `uv python install 3.12` installs a version
  - `uv python pin 3.12` writes `.python-version`
  - `uv venv --python 3.12` creates a venv with that version
- Tools:
  - `uvx <tool>` runs a tool once in a temporary environment
  - `uv tool install <tool>` installs it permanently
- Scripts: `uv add --script example.py requests` writes the dependencies into the script itself, then `uv run example.py` runs it.
- `uv self update` upgrades a standalone install. Avoid it while a version is pinned.
