# healthcheck

A command-line tool that checks whether a list of URLs is reachable. All URLs are requested concurrently.

## Requirements

- Python 3.12
- uv

## Setup

```bash
cd day-2/healthcheck
uv sync
```

`uv sync` creates an isolated `.venv` and installs the exact dependency versions from `uv.lock`.

## Usage

```bash
uv run healthcheck urls.txt
uv run healthcheck urls.txt --timeout 2
uv run healthcheck urls.txt --verbose
```

| Argument | Description |
|----------|-------------|
| `file` | Text file with one URL per line. Blank lines and lines starting with `#` are ignored. |
| `-t`, `--timeout` | Seconds to wait for each request (default: 5) |
| `-v`, `--verbose` | Show debug messages |

Example output:

```
01:58:18 INFO     Checking 4 URLs (timeout 5.0s)
01:58:19 INFO     UP    https://www.python.org (200, 278 ms)
01:58:19 INFO     UP    https://docs.astral.sh/uv/ (200, 164 ms)
01:58:19 WARNING  DOWN  https://httpbin.org/status/404 (404)
01:58:19 ERROR    ERROR https://this-domain-does-not-exist.invalid (ConnectError)
01:58:19 INFO     Summary: 2 up, 1 down, 1 error
```

A URL is classified as follows:

| Status | Condition |
|--------|-----------|
| `up` | the response status code is below 400 |
| `down` | the response status code is 400 or above |
| `error` | no response, for example a timeout or DNS failure |

### Exit codes

| Code | Meaning |
|------|---------|
| `0` | every URL is up |
| `1` | at least one URL is down or failed |
| `2` | the file is missing or contains no URLs |

## Code Quality

```bash
uv run ruff check .
uv run ruff format .
```

## Implementation

All code is in `src/healthcheck/cli.py`.

| Concept | Where |
|---------|-------|
| CLI parsing | `argparse` in `parse_args()` |
| Type hints | every function is annotated; `type Url = str` alias; `Sequence` and `Iterator` from `collections.abc`; `int \| None` (equivalent to `Optional[int]`) |
| Dataclasses | `CheckResult` (`frozen=True`) and `Summary` (`field(default_factory=list)`) |
| Enums | `Status(StrEnum)` with the values `up`, `down` and `error` |
| Pathlib | the input file is a `Path` (`is_file()`, `open()`) |
| Logging | INFO for URLs that are up, WARNING for down, ERROR for failures, DEBUG with `--verbose` |
| Async | `httpx.AsyncClient` with `asyncio.gather()` sends all requests concurrently |
| Generators | `read_urls()` yields URLs one at a time; a generator expression creates the requests |
| Virtual environment | uv project with a pinned Python (`.python-version`) and a lockfile (`uv.lock`) |
| Linting and formatting | Ruff, configured in `pyproject.toml` |
