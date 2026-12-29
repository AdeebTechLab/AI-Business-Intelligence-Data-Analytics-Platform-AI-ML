import time
from collections import defaultdict, deque
from fastapi import Request
from app.core.errors import ApiError

class RateLimiter:
    """Simple in-memory limiter. Good for one backend instance;
    a shared store is needed if the backend is scaled out later."""
    def __init__(self, per_minute):
        self.per_minute = per_minute
        self.hits = defaultdict(deque)

    def check(self, key):
        now = time.monotonic()
        q = self.hits[key]
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise ApiError(429, "rate_limited", "Too many attempts. Please wait a minute and try again.")
        q.append(now)

def auth_rate_limit(request: Request):
    client = request.client.host if request.client else "unknown"
    request.app.state.rate_limiter.check(f"{client}:{request.url.path}")
