import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import get_settings

# In-memory sliding window. Single instance only (use Redis when scaling out).
_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    window = _hits[(ip, request.url.path)]
    now = time.monotonic()

    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= get_settings().rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Too many requests. Please slow down.")
    window.append(now)
