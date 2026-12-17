from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter keyed by client/endpoint."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                raise RateLimitExceededError(retry_after=retry_after)
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def enforce_auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:{ip}", max_requests=settings.AUTH_RATE_LIMIT_PER_MINUTE, window_seconds=60)


async def enforce_api_rate_limit(request: Request) -> None:
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"api:{ip}", max_requests=settings.RATE_LIMIT_REQUESTS_PER_MINUTE, window_seconds=60)
