"""The daily budget guard (spend summed from ai_usage since Eastern midnight) and the per-browser hourly limit."""

from collections import defaultdict, deque
from datetime import UTC, datetime, time, timedelta

from sqlmodel import Session, col, func, select

from ..timeutil import TZ
from .models import AiUsage


def day_bounds(now: datetime) -> tuple[datetime, datetime, datetime]:
    """(start, end) of the local day containing `now` as aware UTC, and the local reset time (aware, next midnight).
    The day is 23 or 25 hours long when the clocks change, because the bounds are real local midnights."""
    local_day = now.astimezone(TZ).date()
    start = datetime.combine(local_day, time.min, tzinfo=TZ)
    reset = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=TZ)
    return start.astimezone(UTC), reset.astimezone(UTC), reset


def spent_today(session: Session, kind: str, now: datetime) -> float:
    start, end, _ = day_bounds(now)
    total = session.exec(
        select(func.coalesce(func.sum(AiUsage.cost_usd), 0.0)).where(
            AiUsage.kind == kind, col(AiUsage.at) >= start, col(AiUsage.at) < end
        )
    ).one()
    return float(total)


def budget_reason(session: Session, kind: str, limit_usd: float, now: datetime) -> str | None:
    """None when there is budget left, else "budget_zero" (cap 0) or "budget_exhausted"."""
    if limit_usd <= 0:
        return "budget_zero"
    return "budget_exhausted" if spent_today(session, kind, now) >= limit_usd else None


def reset_text(now: datetime) -> str:
    """The local reset time for a sentence: "12:00 AM Eastern"."""
    reset = day_bounds(now)[2]
    return f"{reset:%I:%M %p}".lstrip("0") + " Eastern"


def daily_totals(session: Session, since: datetime) -> list[dict]:
    """Spend per local day and kind since `since` (aware), newest day first."""
    rows = session.exec(select(AiUsage).where(col(AiUsage.at) >= since.astimezone(UTC))).all()
    days: dict[str, dict] = defaultdict(lambda: {"chat_usd": 0.0, "digest_usd": 0.0, "calls": 0})
    for row in rows:
        day = days[row.at.astimezone(TZ).date().isoformat()]
        day[f"{row.kind}_usd"] += row.cost_usd
        day["calls"] += 1
    return [
        {
            "date": date,
            "chat_usd": round(d["chat_usd"], 4),
            "digest_usd": round(d["digest_usd"], 4),
            "calls": d["calls"],
        }
        for date, d in sorted(days.items(), reverse=True)
    ]


class HourlyLimiter:
    """Questions per browser in a sliding hour (in memory; the app runs one worker)."""

    WINDOW_S = 3600.0

    def __init__(self) -> None:
        self._asked: defaultdict[str, deque[float]] = defaultdict(deque)

    def _recent(self, owner: str, now: float) -> deque[float]:
        asked = self._asked[owner]
        while asked and now - asked[0] >= self.WINDOW_S:
            asked.popleft()
        if not asked:
            self._asked.pop(owner, None)
        return asked

    def retry_after(self, owner: str, limit: int, now: float) -> int:
        """Seconds until this browser may ask again, 0 when it may now."""
        asked = self._recent(owner, now)
        if len(asked) < limit:
            return 0
        return max(1, int(asked[len(asked) - limit] + self.WINDOW_S - now) + 1)

    def record(self, owner: str, now: float) -> None:
        self._asked[owner].append(now)
