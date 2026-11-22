"""The daily budget guard: Eastern-midnight reset, separate chat and digest caps, cap 0 (sprint 7, lane B)."""

from datetime import UTC, datetime

from app.ai import budget
from app.ai.models import AiUsage
from app.db import open_session

from .ai_helpers import ask, digests, fake_now, make_client, turns, viewer  # noqa: F401


def add_usage(client, kind: str, at: datetime, cost: float) -> None:
    with open_session(client.app.state.rt.db) as session:
        session.add(AiUsage(at=at, kind=kind, model="claude-opus-5-5", cost_usd=cost))
        session.commit()


def utc(*parts) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def test_spend_counts_since_local_midnight(viewer):
    now = utc(2026, 11, 22, 17, 0)  # 12:00 EST
    add_usage(viewer, "chat", utc(2026, 11, 22, 4, 59), 1.0)  # 23:59 EST the day before: not counted
    add_usage(viewer, "chat", utc(2026, 11, 22, 5, 0), 0.25)  # 00:00 EST: counted
    add_usage(viewer, "chat", utc(2026, 11, 22, 16, 0), 0.50)
    add_usage(viewer, "digest", utc(2026, 11, 22, 16, 0), 0.75)
    with open_session(viewer.app.state.rt.db) as session:
        assert budget.spent_today(session, "chat", now) == 0.75
        assert budget.spent_today(session, "digest", now) == 0.75


def test_dst_days_use_real_local_midnights(viewer):
    with open_session(viewer.app.state.rt.db) as session:
        # 2026-11-01 is 25 hours long: EDT midnight 04:00Z to EST midnight 05:00Z the next day
        add_usage(viewer, "chat", utc(2026, 11, 1, 3, 59), 1.0)  # 23:59 EDT on Oct 31
        add_usage(viewer, "chat", utc(2026, 11, 1, 4, 0), 0.1)
        add_usage(viewer, "chat", utc(2026, 11, 2, 4, 59), 0.2)  # 23:59 EST on Nov 1
        add_usage(viewer, "chat", utc(2026, 11, 2, 5, 0), 5.0)  # Nov 2
        assert round(budget.spent_today(session, "chat", utc(2026, 11, 1, 18, 0)), 6) == 0.3
        # 2026-03-08 is 23 hours long: EST midnight 05:00Z to EDT midnight 04:00Z the next day
        add_usage(viewer, "digest", utc(2026, 3, 8, 4, 59), 1.0)  # Mar 7
        add_usage(viewer, "digest", utc(2026, 3, 8, 5, 0), 0.1)
        add_usage(viewer, "digest", utc(2026, 3, 9, 3, 59), 0.2)  # 23:59 EDT on Mar 8
        add_usage(viewer, "digest", utc(2026, 3, 9, 4, 0), 5.0)
        assert round(budget.spent_today(session, "digest", utc(2026, 3, 8, 18, 0)), 6) == 0.3
    start, end, reset = budget.day_bounds(utc(2026, 3, 8, 18, 0))
    assert (end - start).total_seconds() == 23 * 3600 and reset.isoformat() == "2026-03-09T00:00:00-04:00"


def test_chat_at_its_cap_is_503_while_digest_still_works(settings, turns, digests):
    with make_client(settings, ai_chat_daily_usd=1.0) as client:
        add_usage(client, "chat", datetime.now(UTC), 1.0)
        response = ask(client)
        assert response.status_code == 503 and response.json()["code"] == "budget_exhausted"
        assert "resets at 12:00 AM Eastern" in response.json()["detail"]
        status = client.get("/api/ai/status").json()
        assert status["chat_reason"] == "budget_exhausted" and status["digest_reason"] is None
        assert status["enabled"] is True
        assert client.post("/api/ai/digest", json={"window": 1}).status_code == 200
        assert turns.calls == []


def test_digest_at_its_cap_is_503_while_chat_still_works(settings, turns, digests):
    with make_client(settings, ai_digest_daily_usd=1.0) as client:
        add_usage(client, "digest", datetime.now(UTC), 1.0)
        response = client.post("/api/ai/digest", json={"window": 1})
        assert response.status_code == 503 and response.json()["code"] == "budget_exhausted"
        assert client.get("/api/ai/status").json()["digest_reason"] == "budget_exhausted"
        assert ask(client).status_code == 200
        assert digests.calls == 0


def test_cached_digest_is_still_served_when_the_cap_is_hit(settings, digests):
    with make_client(settings, ai_digest_daily_usd=0.05) as client:
        first = client.post("/api/ai/digest", json={"window": 1})
        assert first.status_code == 200  # the call itself cost more than the cap
        assert client.post("/api/ai/digest", json={"window": 1}).json()["id"] == first.json()["id"]
        assert client.get("/api/ai/digest?window=1").status_code == 200


def test_cap_zero_is_budget_zero(settings, turns, digests):
    with make_client(settings, ai_chat_daily_usd=0.0, ai_digest_daily_usd=0.0) as client:
        status = client.get("/api/ai/status").json()
        assert status["chat_reason"] == "budget_zero" and status["digest_reason"] == "budget_zero"
        assert status["chat"] is False and status["digest"] is False
        assert ask(client).status_code == 503
        response = client.post("/api/ai/digest", json={"window": 1})
        assert response.status_code == 503 and response.json()["code"] == "budget_exhausted"
        assert turns.calls == [] and digests.calls == 0


def test_yesterday_spend_does_not_block_today(settings, turns):
    with make_client(settings, ai_chat_daily_usd=1.0) as client:
        add_usage(client, "chat", utc(2026, 11, 22, 4, 59), 5.0)  # 23:59 EST on Nov 21
        fake_now(client, utc(2026, 11, 22, 15, 0))
        assert ask(client).status_code == 200


def test_admin_sees_spend_in_status_and_usage(settings, turns):
    from .ai_helpers import ADMIN_PASSWORD

    with make_client(settings, ADMIN_PASSWORD) as client:
        assert ask(client).status_code == 200  # 1000 + 1000 tokens: $0.024
        spend = client.get("/api/ai/status").json()["spend"]
        assert spend["chat_usd"] == 0.024 and spend["digest_usd"] == 0
        days = client.get("/api/ai/usage").json()["days"]
        assert days[0]["chat_usd"] == 0.024 and days[0]["calls"] == 1
