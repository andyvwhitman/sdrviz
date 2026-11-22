"""AiService: the client, status, budget gates, limits and locks, built once in Runtime."""

import asyncio
import contextlib
import logging
from collections.abc import Coroutine
from datetime import UTC, datetime

from sqlalchemy.engine import Engine
from sqlmodel import Session

from ..config import Settings
from ..db import open_session
from .budget import HourlyLimiter, budget_reason, day_bounds, reset_text, spent_today
from .client import make_client

log = logging.getLogger(__name__)

MCP_URL = "https://dispatch.andyvwhitman.com/mcp"
WINDOWS = (1, 3)


class AiError(Exception):
    """A refusal before the first byte: JSON {"detail": sentence, "code": code} with this HTTP status."""

    def __init__(self, status: int, code: str, detail: str, headers: dict[str, str] | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.headers = headers or {}


class AiService:
    def __init__(self, settings: Settings, db: Engine, client=None):
        """`client` is injected by tests; otherwise it is built from the key, and is None without one."""
        self.settings = settings
        self.db = db
        self.client = client if client is not None else make_client(settings)
        self.bad_key = False  # Anthropic answered 401: AI is off until restart
        self.limiter = HourlyLimiter()
        self.in_flight: set[str] = set()  # browser ids with a question running
        self.digest_runs: dict[int, asyncio.Task] = {}  # one digest call per window at a time
        self._tasks: set[asyncio.Task] = set()
        if self.client is None:
            log.info("AI off: no ANTHROPIC_API_KEY")

    @property
    def enabled(self) -> bool:
        return self.client is not None and not self.bad_key

    @property
    def off_reason(self) -> str | None:
        if self.bad_key:
            return "bad_api_key"
        return None if self.client is not None else "no_api_key"

    def now(self) -> datetime:
        """Aware UTC; tests replace this to move the clock."""
        return datetime.now(UTC)

    def spawn(self, coro: Coroutine) -> asyncio.Task:
        """A task that outlives the request that started it (a browser that leaves must not lose a paid answer)."""
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def start(self) -> None:
        """Called from Runtime.start() on the running loop. Nothing runs in the background: the panel asks."""

    async def stop(self) -> None:
        """Called from Runtime.stop(): cancel running turns and digests, close the client."""
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if self.client is not None and hasattr(self.client, "close"):
            await self.client.close()

    # --- gates and status ----------------------------------------------------------------------------------------

    def chat_reason(self, session: Session, is_admin: bool, now: datetime) -> str | None:
        if self.off_reason:
            return self.off_reason
        if not is_admin and not self.settings.ai_chat_viewers:
            return "viewers_off"
        return budget_reason(session, "chat", self.settings.ai_chat_daily_usd, now)

    def digest_reason(self, session: Session, now: datetime) -> str | None:
        return self.off_reason or budget_reason(session, "digest", self.settings.ai_digest_daily_usd, now)

    def refuse_if_budget_gone(self, reason: str | None, what: str, now: datetime) -> None:
        """503 budget_exhausted for both "used up" and "cap is zero"; the message says which."""
        if reason == "budget_zero":
            raise AiError(503, "budget_exhausted", f"{what} is turned off (its daily budget is zero).")
        if reason == "budget_exhausted":
            raise AiError(
                503, "budget_exhausted", f"Today's {what} budget is used up. It resets at {reset_text(now)}."
            )

    def status(self, is_admin: bool) -> dict:
        s = self.settings
        now = self.now()
        with open_session(self.db) as session:
            chat_reason = self.chat_reason(session, is_admin, now)
            digest_reason = self.digest_reason(session, now)
            spend = None
            if is_admin:
                spend = {
                    "chat_usd": round(spent_today(session, "chat", now), 4),
                    "chat_limit_usd": s.ai_chat_daily_usd,
                    "digest_usd": round(spent_today(session, "digest", now), 4),
                    "digest_limit_usd": s.ai_digest_daily_usd,
                    "resets_at": day_bounds(now)[2].isoformat(),
                }
        return {
            "enabled": self.enabled,
            "reason": self.off_reason,
            "chat": chat_reason is None,
            "chat_reason": chat_reason,
            "digest": digest_reason is None,
            "digest_reason": digest_reason,
            "model": s.ai_model,
            "digest_model": s.ai_digest_model,
            "windows": list(WINDOWS),
            "fresh_min": s.ai_digest_fresh_min,
            "spend": spend,
            "mcp": {"enabled": s.mcp_enabled, "url": MCP_URL},
        }
