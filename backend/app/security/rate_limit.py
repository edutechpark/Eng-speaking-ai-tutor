"""Per-IP rate limiting — sliding-window logic + ASGI middleware.

Pure logic in ``SlidingWindowLimiter`` is unit-testable with an injectable
``now``. The middleware is the thin ASGI glue. In-memory state lives in the
limiter instance — swap for a Redis-backed implementation in Phase 2 by
replacing ``SlidingWindowLimiter`` (interface is just ``allow(key, now)``).

Default budget is conservative for Phase 1 (single anonymous learner). When
auth lands, key the limiter on learner_id instead of IP so multiple users
behind one proxy aren't punished collectively.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from typing import Deque, Dict


class SlidingWindowLimiter:
    """Allow at most ``max_requests`` per ``window_seconds`` per key."""

    def __init__(self, *, max_requests: int, window_seconds: float) -> None:
        if max_requests <= 0 or window_seconds <= 0:
            raise ValueError("max_requests and window_seconds must be > 0")
        self._max = max_requests
        self._window = window_seconds
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, *, now: float) -> bool:
        """Return True if this request is within budget for ``key``."""
        cutoff = now - self._window
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self._max:
                return False
            q.append(now)
            return True

    def retry_after(self, key: str, *, now: float) -> float:
        """Seconds until the oldest hit in window expires (for Retry-After)."""
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0.0
            return max(0.0, self._window - (now - q[0]))


def client_ip(scope) -> str:
    """Pull the request IP from ASGI scope.

    Honors X-Forwarded-For first hop if present (so reverse proxies work),
    falls back to the direct client tuple.
    """
    headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
    xff = headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    client = scope.get("client")
    if client and isinstance(client, (tuple, list)) and client:
        return str(client[0])
    return "unknown"


class RateLimitMiddleware:
    """ASGI middleware enforcing ``SlidingWindowLimiter`` per IP."""

    def __init__(
        self, app, *, limiter: SlidingWindowLimiter, path_prefix: str = "/api/",
    ) -> None:
        self.app = app
        self._limiter = limiter
        self._prefix = path_prefix

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if not path.startswith(self._prefix):
            await self.app(scope, receive, send)
            return
        ip = client_ip(scope)
        now = time.monotonic()
        if not self._limiter.allow(ip, now=now):
            await _send_429(send, self._limiter.retry_after(ip, now=now))
            return
        await self.app(scope, receive, send)


async def _send_429(send, retry_after_s: float) -> None:
    body = json.dumps({
        "error": "rate_limited",
        "detail": f"Too many requests; retry after ~{retry_after_s:.1f}s.",
        "trace_id": "",
    }).encode()
    await send({
        "type": "http.response.start",
        "status": 429,
        "headers": [
            (b"content-type", b"application/json"),
            (b"retry-after", f"{int(retry_after_s) + 1}".encode()),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})
