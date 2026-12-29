import time

from fastapi import Request


async def add_response_headers(request: Request, call_next):
    """Runs around every request: timing, plus headers that every response needs."""
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    # Responses carry personal data and tokens: browsers and proxies must not store them, guess
    # their type, or show them inside another site's frame.
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response
