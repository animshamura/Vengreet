"""In-memory sliding-window limiter (single process). Swap for Redis in multi-worker deploys."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException

from app.core.config import settings


class RateLimiter:
    def __init__(self, limit: int, window: int = 60):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Too many requests")
        q.append(now)

    def reset(self) -> None:
        self.hits.clear()


login_limiter = RateLimiter(settings.login_rate_limit_per_minute)
portal_limiter = RateLimiter(30)       # vendor portal posts per vendor per minute
webhook_limiter = RateLimiter(600)     # inbound provider webhooks per minute
