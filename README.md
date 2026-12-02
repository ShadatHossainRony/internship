# Complete Internship

## Day 1: Development Environment Setup

### Requirements

| Tool | Version | Installation method |
|------|---------|---------------------|
| Visual Studio Code | 1.148.0 | Snap |
| Python | 3.12.3 | Ubuntu system package |
| uv | 0.12.3 | Standalone installer (pinned) |
| Node.js | 20.20.2 | nvm 0.39.7 |
| pnpm | 12.3.4 | npm |
| Docker Engine | 29.9.3 | Docker apt repository |
| Docker Compose | 5.7.0 | Docker apt repository |
| Git | 2.43.0 | Ubuntu apt |
| DBeaver Community | 25.3.3 | `.deb` package |

Platform: Ubuntu 24.04 LTS (x86_64).

### Installation

#### Visual Studio Code

```bash
sudo snap install code --classic
code --version
```

#### Python

Python 3.12 is included with Ubuntu 24.04.

```bash
python3 --version
```

#### uv

Install a pinned version of uv:

```bash
curl -LsSf https://astral.sh/uv/0.12.3/install.sh | sh
uv --version
```

#### Node.js and pnpm

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash
source ~/.bashrc
nvm install 20
nvm alias default 20
npm install -g pnpm

node --version
pnpm --version
```

#### Docker Engine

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
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
```

Verify:

```bash
docker --version
docker compose version
sudo docker run --rm hello-world
```

#### Git

```bash
sudo apt install git
git config --global user.name  "<name>"
git config --global user.email "<email>"
git config --list
```

#### DBeaver

Download the DBeaver Community `.deb` package from <https://dbeaver.io/download/> and install it:

```bash
sudo apt install ./dbeaver-ce_25.3.3_amd64.deb
```

#### FastAPI

Create a FastAPI project with uv:

```bash
uv init my-api
cd my-api
uv add "fastapi[standard]"
```

`main.py`:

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

The API is served at <http://127.0.0.1:8000>, and the interactive documentation at <http://127.0.0.1:8000/docs>.

### Git Workflow

```bash
git init -b main
git switch -c docs/day-1-setup
git add README.md
git commit -m "docs: add day-1 environment setup README"
git remote add origin <repository-url>
git push -u origin docs/day-1-setup
```

Then open a pull request from `docs/day-1-setup` into `main`.

### Reference Notes

#### Pro Git: Chapters 1–3

Source: <https://git-scm.com/book/en/v2>

- Git is a distributed version control system, so every clone contains the full project history.
- Git stores snapshots of the project rather than file differences, and all content is checksummed with SHA-1.
- A file is in one of three states: modified, staged, or committed. These correspond to the working tree, the staging area, and the `.git` directory.
- Git configuration has three levels: `--system`, `--global`, and `--local`. More specific levels override broader ones.
- Common commands:
  - `git init`, `git clone`
  - `git status`, `git add`, `git diff`, `git diff --staged`
  - `git commit`, `git log`
- Undoing changes:
  - `git commit --amend` changes the last commit.
  - `git restore --staged <file>` unstages a file.
  - `git restore <file>` discards working-tree changes.
- Working with remotes:
  - `git remote -v`
  - `git fetch` downloads data without merging it.
  - `git pull` is a fetch followed by a merge.
  - `git push`
- A branch is a movable pointer to a commit, and `HEAD` points to the current branch. Use `git switch -c <name>` to create a branch and switch to it.
- A merge either fast-forwards (linear history) or creates a three-way merge commit (diverged history). To resolve a conflict, edit the file, run `git add`, then `git commit`.
- Rebasing replays commits on top of another branch. Commits that have already been shared with others should not be rebased.

#### Conventional Commits

Source: <https://www.conventionalcommits.org/en/v1.0.0/>

- Format:

  ```
  <type>[optional scope]: <description>

  [optional body]

  [optional footer(s)]
  ```

- Types and their effect on Semantic Versioning (SemVer):
  - `fix` → PATCH release
  - `feat` → MINOR release
  - A breaking change (`!` after the type or scope, or a `BREAKING CHANGE:` footer) → MAJOR release
- Other common types are `docs`, `build`, `chore`, `ci`, `style`, `refactor`, `perf`, and `test`.
- Examples:
  - `docs: correct spelling of CHANGELOG`
  - `feat(api)!: send an email to the customer when a product is shipped`

#### uv

Source: <https://docs.astral.sh/uv/>

- uv is a Python package and project manager written in Rust. It replaces pip, pip-tools, pipx, poetry, pyenv, and virtualenv.
- To install a pinned version: `curl -LsSf https://astral.sh/uv/<version>/install.sh | sh`
- Project commands:
  - `uv init` creates a project.
  - `uv add` adds a dependency.
  - `uv run` runs a command in the project environment.
  - `uv lock` writes the lockfile.
  - `uv sync` installs the locked dependencies.
- Python version management:
  - `uv python install <version>`
  - `uv python pin <version>`
- Tools:
  - `uvx <tool>` runs a tool without installing it.
  - `uv tool install <tool>` installs it.
