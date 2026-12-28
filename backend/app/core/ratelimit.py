"""Rate limiting. With REDIS_URL set the counters are shared by every API process; otherwise per process."""
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException

from app.core.config import settings

_redis = None
if settings.redis_url:
    import redis
    _redis = redis.Redis.from_url(settings.redis_url, socket_timeout=2)

# Sliding window, executed atomically inside Redis and timed by the Redis clock.
_SCRIPT = """
local t = redis.call('TIME')
local now = t[1] + t[2] / 1000000
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - tonumber(ARGV[2]))
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then return 0 end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('EXPIRE', KEYS[1], ARGV[2])
return 1
"""


class RateLimiter:
    def __init__(self, limit: int, window: int = 60, name: str = "default"):
        self.limit, self.window, self.name = limit, window, name
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        if _redis is not None:
            # If Redis is unreachable this raises, so requests fail rather than run unlimited.
            ok = _redis.eval(_SCRIPT, 1, f"rl:{self.name}:{key}", self.limit, self.window, uuid.uuid4().hex)
            if not ok:
                raise HTTPException(429, "Too many requests")
            return
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Too many requests")
        q.append(now)

    def reset(self) -> None:
        self.hits.clear()


def claim_run(name: str, seconds: int) -> bool:
    """True for exactly one process per period when Redis is shared; always True without it."""
    return _redis is None or bool(_redis.set(f"lock:{name}", "1", nx=True, ex=seconds))


login_limiter = RateLimiter(settings.login_rate_limit_per_minute, name="login")
portal_limiter = RateLimiter(30, name="portal")       # vendor portal posts per vendor per minute
webhook_limiter = RateLimiter(600, name="webhook")    # inbound provider webhooks per minute
