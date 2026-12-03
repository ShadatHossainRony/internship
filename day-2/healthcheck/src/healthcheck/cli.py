"""Check whether a list of URLs is reachable, concurrently."""

import argparse
import asyncio
import logging
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum, auto
from pathlib import Path

import httpx

type Url = str

logger = logging.getLogger("healthcheck")


class Status(StrEnum):
    UP = auto()
    DOWN = auto()
    ERROR = auto()


@dataclass(frozen=True)
class CheckResult:
    url: Url
    status: Status
    status_code: int | None = None
    elapsed_ms: float = 0.0
    error: str | None = None


@dataclass
class Summary:
    results: list[CheckResult] = field(default_factory=list)

    def count(self, status: Status) -> int:
        return sum(1 for result in self.results if result.status is status)

    @property
    def all_up(self) -> bool:
        return self.count(Status.UP) == len(self.results)


def read_urls(path: Path) -> Iterator[Url]:
    """Yield URLs from a file one at a time, skipping blank lines and comments."""
    with path.open(encoding="utf-8") as file:
        for line in file:
            url = line.strip()
            if url and not url.startswith("#"):
                yield url


async def check_url(client: httpx.AsyncClient, url: Url) -> CheckResult:
    logger.debug("Checking %s", url)
    start = time.perf_counter()
    try:
        response = await client.get(url)
    except httpx.HTTPError as exc:
        return CheckResult(url=url, status=Status.ERROR, error=type(exc).__name__)

    elapsed_ms = (time.perf_counter() - start) * 1000
    status = Status.UP if response.status_code < 400 else Status.DOWN
    return CheckResult(url, status, response.status_code, elapsed_ms)


async def check_all(urls: Sequence[Url], timeout: float) -> Summary:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        results = await asyncio.gather(*(check_url(client, url) for url in urls))
    return Summary(results=list(results))


def log_result(result: CheckResult) -> None:
    if result.status is Status.UP:
        logger.info("UP    %s (%d, %.0f ms)", result.url, result.status_code, result.elapsed_ms)
    elif result.status is Status.DOWN:
        logger.warning("DOWN  %s (%d)", result.url, result.status_code)
    else:
        logger.error("ERROR %s (%s)", result.url, result.error)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="healthcheck",
        description="Check whether a list of URLs is reachable.",
    )
    parser.add_argument("file", type=Path, help="text file with one URL per line")
    parser.add_argument(
        "-t", "--timeout", type=float, default=5.0, help="seconds per request (default: 5)"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="show debug messages")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    path: Path = args.file
    if not path.is_file():
        logger.error("File not found: %s", path)
        return 2

    urls = list(read_urls(path))
    if not urls:
        logger.error("No URLs found in %s", path)
        return 2

    logger.info("Checking %d URLs (timeout %.1fs)", len(urls), args.timeout)
    summary = asyncio.run(check_all(urls, args.timeout))

    for result in summary.results:
        log_result(result)

    logger.info(
        "Summary: %d up, %d down, %d error",
        summary.count(Status.UP),
        summary.count(Status.DOWN),
        summary.count(Status.ERROR),
    )
    return 0 if summary.all_up else 1


if __name__ == "__main__":
    sys.exit(main())
