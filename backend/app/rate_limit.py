import time
from collections import defaultdict, deque

from fastapi import Request

from app.errors import AppError


class RateLimiter:
    """Sliding window, in memory. Enough for one process; several would need a shared store."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and hits[0] <= now - window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise AppError(
                "RATE_LIMITED",
                "Too many requests.",
                f"Wait {int(hits[0] + window_seconds - now) + 1} seconds and try again.",
                http_status=429,
            )
        hits.append(now)

    def clear(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


def limit_by_ip(action: str, limit: int, window_seconds: int):
    """A FastAPI dependency that limits one action per client address."""

    async def check(request: Request) -> None:
        limiter.hit(f"{action}:{request.client.host}", limit, window_seconds)

    return check
