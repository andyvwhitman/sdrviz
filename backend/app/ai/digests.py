"""Stored digests and the rules for making a new one (architecture.md section 7). GET never reaches here."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session, col, select

from ..db import open_session
from ..queries import digest_input
from ..timeutil import local_iso
from . import digest
from .budget import budget_reason
from .models import AiDigest, AiUsage
from .service import AiError, AiService

log = logging.getLogger(__name__)

MIN_USABLE = 3  # fewer usable transmissions than this is a quiet window: stored, no call
FAILED_RETRY_S = 120  # after a failed call, wait this long before paying for another


def to_object(row: dict, fresh_min: int, now: datetime) -> dict:
    """The digest object of Interface 6 from a stored row (a dict; times aware UTC) at `now`."""
    body = row["body"] or {}
    age_s = max(0, int((now - row["generated_at"]).total_seconds()))
    return {
        "id": row["id"],
        "window_hours": row["window_hours"],
        "since": local_iso(row["since"]),
        "until": local_iso(row["until"]),
        "generated_at": local_iso(row["generated_at"]),
        "age_s": age_s,
        "fresh": age_s < fresh_min * 60,
        "state": row["state"],
        "model": row["model"],
        "headline": body.get("headline", ""),
        "topics": body.get("topics", []),
        "quality_note": body.get("quality_note", ""),
        "stats": row["stats"],
    }


def _latest(session: Session, window: int, states: tuple[str, ...]) -> dict | None:
    row = session.exec(
        select(AiDigest)
        .where(AiDigest.window_hours == window, col(AiDigest.state).in_(states))
        .order_by(col(AiDigest.generated_at).desc(), col(AiDigest.id).desc())
        .limit(1)
    ).first()
    return row.model_dump() if row else None


def latest_good(db: Engine, window: int, fresh_min: int, now: datetime) -> dict | None:
    """What GET serves: the newest done or quiet digest of the window, never a failed one."""
    with open_session(db) as session:
        row = _latest(session, window, ("done", "quiet"))
    return to_object(row, fresh_min, now.astimezone(UTC)) if row else None


async def ensure(svc: AiService, window: int, ro_engine: Engine) -> dict:
    """POST: the cached digest, or a new one. One call per window at a time: a second caller gets the same result."""
    if not svc.enabled:
        raise AiError(503, "ai_off", "AI is off on this server.")
    task = svc.digest_runs.get(window)
    if task is None:
        task = svc.spawn(_make(svc, window, ro_engine))
        svc.digest_runs[window] = task
        task.add_done_callback(lambda _: svc.digest_runs.pop(window, None))
    return await asyncio.shield(task)  # a browser that leaves does not cancel the paid call


def _store(db: Engine, row: AiDigest, usage: AiUsage | None = None) -> dict:
    with open_session(db) as session:
        session.add(row)
        if usage:
            session.add(usage)
        session.commit()
        session.refresh(row)
        return row.model_dump()


def _touch(db: Engine, row_id: int, now: datetime) -> dict:
    """The input has not changed: the digest is current as of now."""
    with open_session(db) as session:
        row = session.get(AiDigest, row_id)
        row.generated_at = now
        session.add(row)
        session.commit()
        return row.model_dump()


def _gate(db: Engine, svc: AiService, now: datetime) -> None:
    with open_session(db) as session:
        reason = budget_reason(session, "digest", svc.settings.ai_digest_daily_usd, now)
        svc.refuse_if_budget_gone(reason, "digest", now)


def _build_input(ro_engine: Engine, window: int, now: datetime) -> dict:
    with Session(ro_engine) as session:
        return digest_input.build_digest_input(session, window, now)


async def _make(svc: AiService, window: int, ro_engine: Engine) -> dict:
    settings = svc.settings
    now = svc.now()
    now_db = now.astimezone(UTC)
    fresh_min = settings.ai_digest_fresh_min

    def as_object(row: dict) -> dict:
        return to_object(row, fresh_min, now_db)

    def stale_or_fail(good: dict | None, why: str) -> dict:
        if good is not None:
            return as_object(good)
        raise AiError(502, "digest_failed", f"The digest could not be made: {why}")

    def read() -> tuple[dict | None, dict | None]:
        with open_session(svc.db) as session:
            return _latest(session, window, ("done", "quiet")), _latest(session, window, ("failed",))

    good, failed = await asyncio.to_thread(read)
    if good and (now_db - good["generated_at"]).total_seconds() < fresh_min * 60:
        return as_object(good)
    failed_recently = failed and (now_db - failed["generated_at"]).total_seconds() < FAILED_RETRY_S
    if failed_recently and (not good or failed["generated_at"] > good["generated_at"]):
        return stale_or_fail(good, failed["error"] or "the last attempt failed")

    data = await asyncio.to_thread(_build_input, ro_engine, window, now)
    if good and good["input_hash"] == data["input_hash"]:
        return as_object(await asyncio.to_thread(_touch, svc.db, good["id"], now_db))

    row = AiDigest(
        window_hours=window,
        since=now_db - timedelta(hours=window),
        until=now_db,
        generated_at=now_db,
        state="quiet",
        stats=data["stats"],
        input_hash=data["input_hash"],
    )
    used = data["stats"]["used"]
    if used < MIN_USABLE:
        row.body = {"headline": f"Quiet: {used} usable transmissions", "topics": [], "quality_note": ""}
        return as_object(await asyncio.to_thread(_store, svc.db, row))

    await asyncio.to_thread(_gate, svc.db, svc, now)
    try:
        result = await digest.generate_digest(svc.client, settings, data)
    except Exception as exc:  # DigestFailed, or anything unexpected: the last good digest keeps being served
        log.warning("digest %sh failed: %s", window, exc if isinstance(exc, digest.DigestFailed) else repr(exc))
        failed_row = AiDigest(
            window_hours=window, since=row.since, until=row.until, generated_at=now_db, state="failed",
            input_hash=data["input_hash"], model=settings.ai_digest_model, error=str(exc)[:500],
        )
        await asyncio.to_thread(_store, svc.db, failed_row)
        return stale_or_fail(good, "try again in a few minutes.")

    row.state = "done"
    row.body = result.body
    row.model = result.model
    row.cost_usd = result.usage.cost_usd
    usage = AiUsage(
        at=now_db,
        kind="digest",
        model=result.usage.model,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        cache_read_tokens=result.usage.cache_read_tokens,
        cache_write_tokens=result.usage.cache_write_tokens,
        cost_usd=result.usage.cost_usd,
    )
    return as_object(await asyncio.to_thread(_store, svc.db, row, usage))
