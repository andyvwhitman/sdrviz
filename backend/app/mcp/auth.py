"""The only gate on /mcp: a bearer token, a per-token rate limit and a per-address limit on bad tokens."""

import json
import time
from collections import defaultdict, deque
from collections.abc import Callable

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from ..auth import LoginLimiter
from ..db import open_session
from ..runtime import Runtime
from .tokens import utc_now, verify_token

WINDOW_S = 60.0
WWW_AUTHENTICATE = "Bearer"


class RateLimiter:
    """At most `limit` calls per token in any 60 seconds (in memory, sliding window)."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._calls: defaultdict[int, deque[float]] = defaultdict(deque)

    def take(self, key: int, now: float | None = None) -> float:
        """0.0 when the call is allowed (and counted); otherwise the seconds until a slot frees up."""
        now = time.monotonic() if now is None else now
        calls = self._calls[key]
        while calls and now - calls[0] >= WINDOW_S:
            calls.popleft()
        if len(calls) >= self.limit:
            return calls[0] + WINDOW_S - now
        calls.append(now)
        return 0.0


async def _reply(send: Send, status: int, detail: str, headers: dict[str, str] | None = None) -> None:
    body = json.dumps({"detail": detail}).encode()
    raw = {"content-type": "application/json", "content-length": str(len(body)), **(headers or {})}
    await send(
        {"type": "http.response.start", "status": status, "headers": [(k.encode(), v.encode()) for k, v in raw.items()]}
    )
    await send({"type": "http.response.body", "body": body})


def _retry_after(seconds: float) -> dict[str, str]:
    return {"Retry-After": str(max(1, round(seconds + 0.5)))}


class BearerTokenMiddleware:
    """Wraps the MCP app. 401 without a live token, 429 over the limits; nothing else passes."""

    def __init__(self, app: ASGIApp, get_runtime: Callable[[], Runtime], calls_per_minute: int) -> None:
        self.app = app
        self.get_runtime = get_runtime
        self.rate = RateLimiter(calls_per_minute)
        self.failures = LoginLimiter()  # bad tokens per client address

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return  # /mcp speaks HTTP only: anything else is dropped
        client = scope["client"][0] if scope.get("client") else "unknown"
        if wait := self.failures.retry_after(client):
            await _reply(send, 429, "Too many failed attempts; try again shortly", _retry_after(wait))
            return
        header = Headers(scope=scope).get("authorization", "")
        scheme, _, supplied = header.partition(" ")
        row = None
        if scheme.lower() == "bearer" and supplied.strip():
            with open_session(self.get_runtime().db) as session:
                row = verify_token(session, supplied.strip(), utc_now())
                token_id = row.id if row else None
        if row is None:
            self.failures.record(client)
            await _reply(send, 401, "Invalid or missing token", {"WWW-Authenticate": WWW_AUTHENTICATE})
            return
        if wait := self.rate.take(token_id):
            await _reply(send, 429, "Rate limit: too many calls this minute", _retry_after(wait))
            return
        self.failures.clear(client)
        await self.app(scope, receive, send)
