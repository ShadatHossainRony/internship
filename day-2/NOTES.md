# Day 2: Python for Backend Engineers

These notes cover the Day 2 topics: production Python conventions, type safety, concurrency and tooling. The examples target Python 3.12.

## 1. Typing

Type hints make an interface self-documenting. A static checker such as mypy or pyright can then verify how it is used. Hints are not enforced at runtime.

```python
from collections.abc import Callable, Sequence
from typing import Optional, TypeAlias, Union

UserId: TypeAlias = int
Handler: TypeAlias = Callable[[str], None]


def find_user(user_id: UserId) -> Optional[str]:
    ...


def parse(value: Union[int, str]) -> int:
    return int(value)


def total(prices: Sequence[float]) -> float:
    return sum(prices)


def run(handler: Handler, message: str) -> None:
    handler(message)
```

| Construct | Meaning | Modern syntax |
|-----------|---------|---------------|
| `Optional[X]` | `X` or `None` | `X \| None` |
| `Union[X, Y]` | either `X` or `Y` | `X \| Y` |
| `Sequence[X]` | any read-only ordered collection (list, tuple, …) | — |
| `Callable[[A, B], R]` | a function taking `A`, `B` and returning `R` | — |
| `TypeAlias` | names a complex type | `type UserId = int` (3.12+) |

Guidelines:

- Annotate every parameter and return value, including `-> None`.
- Accept abstract types such as `Sequence` and `Mapping` in parameters, and return concrete types such as `list` and `dict`.
- Use the built-in generics (`list[int]`, `dict[str, int]`) rather than `typing.List` and `typing.Dict`.
- Import abstract collection types from `collections.abc`.

## 2. Dataclasses

`@dataclass` generates `__init__`, `__repr__` and `__eq__` from the class's annotated fields.

```python
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Money:
    amount: int
    currency: str = "USD"


@dataclass
class Order:
    order_id: int
    items: list[str] = field(default_factory=list)
    total: Money = field(default_factory=lambda: Money(0))
```

- **`frozen=True`** makes instances immutable. Assigning to a field raises `FrozenInstanceError`, and the instances become hashable, so they can be used as dict keys or set members.
- **`field(default_factory=...)`** is required for mutable defaults. Writing `items: list[str] = []` raises a `ValueError` so that instances can't share a list.
- Other options:
  - `order=True` adds comparison operators.
  - `slots=True` uses less memory.
  - `kw_only=True` makes every field keyword-only.
- `__post_init__` runs after the generated `__init__` and is the place for validation.

## 3. Enums

Enums restrict a value to a fixed set of named states. They replace "magic" strings and integers.

```python
from enum import Enum, StrEnum, auto


class Status(StrEnum):
    PENDING = auto()   # value "pending"
    ACTIVE = auto()
    CLOSED = auto()


class Priority(Enum):
    LOW = 1
    HIGH = 2


Status("active")        # Status.ACTIVE
Status("unknown")       # ValueError: invalid input is rejected
Status.ACTIVE == "active"  # True: StrEnum members are strings
```

- `StrEnum` (Python 3.11+) members behave like strings, so they work directly in JSON, database columns and CLI arguments.
- With `StrEnum`, `auto()` produces the lower-case member name.
- Converting a raw value with `Status(value)` validates it at the boundary of the program.

## 4. Pathlib

`pathlib.Path` represents a filesystem path as an object. It replaces string concatenation and `os.path` functions.

```python
from pathlib import Path

base = Path.home() / "projects"
config = base / "app" / "config.toml"

config.exists()
config.suffix            # ".toml"
config.stem              # "config"
config.parent            # .../projects/app
config.parent.mkdir(parents=True, exist_ok=True)
config.write_text("debug = true\n", encoding="utf-8")
text = config.read_text(encoding="utf-8")

for path in base.rglob("*.py"):   # recursive search
    print(path.name)
```

| `os.path` / `os` | `pathlib` |
|------------------|-----------|
| `os.path.join(a, b)` | `Path(a) / b` |
| `os.path.exists(p)` | `p.exists()` |
| `os.path.basename(p)` | `p.name` |
| `os.path.splitext(p)[1]` | `p.suffix` |
| `os.makedirs(p, exist_ok=True)` | `p.mkdir(parents=True, exist_ok=True)` |
| `glob.glob("**/*.py", recursive=True)` | `Path().rglob("*.py")` |

## 5. Logging

The `logging` module records messages with a severity level, a timestamp and the name of the module that produced them. Its output can be filtered and sent to different destinations. `print()` provides none of this.

```python
import logging

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    logger.debug("Hidden at INFO level")
    logger.info("Service started")
    logger.warning("Disk usage at %d%%", 85)
    try:
        1 / 0
    except ZeroDivisionError:
        logger.exception("Calculation failed")  # ERROR + traceback
```

| Level | Use for |
|-------|---------|
| `DEBUG` | detailed diagnostic information |
| `INFO` | normal operational events |
| `WARNING` | something unexpected that does not stop the program |
| `ERROR` | an operation failed |
| `CRITICAL` | the program cannot continue |

Guidelines:

- Create one logger per module with `logging.getLogger(__name__)`.
- Configure logging once, at the application's entry point, never in library code.
- Pass values as arguments (`logger.info("User %s", user_id)`) rather than as f-strings, so the message is only formatted when it is actually emitted.
- Use `logger.exception(...)` inside an `except` block to include the traceback.

## 6. Async (asyncio)

`asyncio` runs many I/O-bound tasks concurrently on a single thread using cooperative multitasking.

- **Coroutine:** a function defined with `async def`. Calling it returns a coroutine object; nothing runs until it is awaited or scheduled.
- **`await`:** suspends the current coroutine until the awaited operation finishes. While it waits, the event loop runs other tasks.
- **Event loop:** schedules and switches between tasks. `asyncio.run()` creates and runs it.
- **Task:** a coroutine scheduled to run concurrently, created with `asyncio.create_task()` or inside an `asyncio.TaskGroup`.

```python
import asyncio


async def fetch(name: str, delay: float) -> str:
    await asyncio.sleep(delay)  # stands in for network or disk I/O
    return f"{name} done"


async def main() -> None:
    results = await asyncio.gather(fetch("a", 1), fetch("b", 1), fetch("c", 1))
    print(results)  # finishes in about 1 second, not 3

    async with asyncio.TaskGroup() as tg:  # Python 3.11+
        t1 = tg.create_task(fetch("x", 0.5))
        t2 = tg.create_task(fetch("y", 0.5))
    print(t1.result(), t2.result())


asyncio.run(main())
```

Pitfalls:

- A blocking call such as `time.sleep()`, `requests.get()` or a heavy computation stops the whole event loop. Use async libraries, or `await asyncio.to_thread(func)` for blocking code.
- Async helps with I/O-bound work. It does not speed up CPU-bound work.
- Forgetting `await` returns a coroutine object instead of the result, and Python warns "coroutine was never awaited".

## 7. Generators

A generator produces values one at a time with `yield`, keeping only its current state in memory. This makes it suitable for streaming large datasets.

```python
from collections.abc import Iterator
from pathlib import Path


def read_lines(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8") as f:
        for line in f:
            yield line.rstrip("\n")


def errors_only(lines: Iterator[str]) -> Iterator[str]:
    return (line for line in lines if "ERROR" in line)  # generator expression


count = sum(1 for _ in errors_only(read_lines(Path("app.log"))))
```

- Evaluation is lazy: each value is computed only when it is requested, for example by a `for` loop or `next()`.
- `[x * 2 for x in data]` builds a full list in memory. `(x * 2 for x in data)` produces the values one at a time.
- A generator can be iterated only once.
- Generators can be chained into pipelines (read → filter → transform) without creating intermediate lists.
- `yield from other_iterable` delegates to another iterable.

## 8. Virtual Environments and Package Management

Each project gets its own isolated environment with pinned dependencies, and nothing is installed into the system Python. With uv:

```bash
uv init my-cli          # creates pyproject.toml, .python-version and a sample main.py
cd my-cli
uv python pin 3.12      # pin the Python version
uv add typer            # runtime dependency → pyproject.toml + uv.lock
uv add --dev ruff       # development-only dependency
uv run python main.py   # runs inside the project's .venv
uv sync                 # recreate .venv exactly from uv.lock
```

| File | Purpose | Commit it? |
|------|---------|------------|
| `pyproject.toml` | declared dependencies and project metadata | Yes |
| `uv.lock` | exact resolved versions of every package | Yes |
| `.python-version` | pinned Python version | Yes |
| `.venv/` | the installed environment | No; add it to `.gitignore` |

## 9. Ruff (linting and formatting)

Ruff is a fast Python linter and formatter.

```bash
uv run ruff check .          # lint
uv run ruff check . --fix    # lint and fix what can be fixed automatically
uv run ruff format .         # format
uv run ruff format --check . # check formatting without changing files
```

Ruff can be configured in `pyproject.toml`:

```toml
[tool.ruff]
line-length = 88
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]  # pycodestyle, pyflakes, isort, pyupgrade, bugbear
```

## 10. Study Resources

- [Python `typing` module documentation](https://docs.python.org/3/library/typing.html)
- [Real Python: Python Type Checking](https://realpython.com/python-type-checking/)
- [Real Python: Data Classes in Python](https://realpython.com/python-data-classes/)
- [Python `asyncio` documentation](https://docs.python.org/3/library/asyncio.html)
- [Real Python: Async IO in Python](https://realpython.com/async-io-python/)
- [Ruff documentation](https://docs.astral.sh/ruff/)
- ArjanCodes, "Python Type Hints" (YouTube)
- mCoding, "Python Generators" (YouTube)

## 11. Assignment Requirements

Write a small CLI application inside an isolated virtual environment:

- [ ] Parse arguments and options with `argparse` or `typer`.
- [ ] Type-annotate every function, argument and return value.
- [ ] Use leveled `logging` instead of `print()` for operational messages and errors.
- [ ] Run `ruff check` and `ruff format`, and resolve every warning before submitting.
