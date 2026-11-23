"""Decision 104: a chat turn that errors or is abandoned still records the usage Anthropic billed, and stores nothing
else. FakeClaude end to end through the real route."""

import asyncio
import contextlib

import anthropic

from app.ai import budget
from app.ai.chat import run_turn
from app.ai.models import AiMessage, AiUsage
from app.ai.pricing import Usage
from app.db import open_session

from .ai_helpers import ask, parse_sse
from .fake_claude import FakeClaude, api_error, message, text_block, tool_use_block
from .test_ai_chat import NOW, Tools, make_settings
from .test_ai_chat_api import rows
from .test_ai_e2e import make, seed  # noqa: F401

STEP1 = {"input_tokens": 1000, "output_tokens": 1000}  # $0.024 on opus 5.5
STEP1_COST = 0.024


def tool_step():
    return message([tool_use_block("a", "search_transcripts", {"query": "x"})], "tool_use", **STEP1)


async def collect(fake, on_usage=None):
    return [e async for e in run_turn(fake, make_settings(), [], "q", NOW, Tools(), on_usage)]


def test_error_event_carries_the_usage_so_far():
    seen = []
    events = asyncio.run(collect(FakeClaude([tool_step(), api_error(anthropic.RateLimitError, 429)]), seen.append))
    assert events[-1].kind == "error"
    usage = events[-1].data["usage"]
    assert usage == Usage("claude-opus-5-5", 1000, 1000) and usage.cost_usd == STEP1_COST
    assert seen == [usage]


def test_failure_before_any_response_carries_no_usage():
    events = asyncio.run(collect(FakeClaude([api_error(anthropic.RateLimitError, 429)])))
    assert "usage" not in events[-1].data


def test_upstream_error_on_step_two_records_step_one(settings, make):
    seed(settings)
    client = make([tool_step(), api_error(anthropic.InternalServerError, 500)])
    events = parse_sse(ask(client).text)
    assert events[-1][0] == "error" and "usage" not in events[-1][1]  # never sent to the browser
    usage = rows(client, AiUsage)
    assert len(usage) == 1 and usage[0].kind == "chat" and usage[0].cost_usd == STEP1_COST
    assert rows(client, AiMessage) == []
    with open_session(client.app.state.rt.db) as session:  # the budget guard sees it
        assert budget.spent_today(session, "chat", NOW) == STEP1_COST


def test_cancel_after_step_one_records_it(settings, make):
    seed(settings)
    client = make([tool_step(), asyncio.CancelledError()])  # the turn task is cancelled at step 2, as on shutdown
    with contextlib.suppress(BaseException):  # the cancelled stream may surface in the test client
        ask(client)
    usage = rows(client, AiUsage)
    assert len(usage) == 1 and usage[0].cost_usd == STEP1_COST
    assert rows(client, AiMessage) == []
    assert client.app.state.rt.ai.in_flight == set()


def test_done_writes_exactly_one_row(settings, make):
    client = make([message([text_block("Quiet.")], **STEP1)])
    assert parse_sse(ask(client).text)[-1][0] == "done"
    usage = rows(client, AiUsage)
    assert len(usage) == 1 and usage[0].cost_usd == STEP1_COST
    assert len(rows(client, AiMessage)) > 0


def test_a_turn_billed_nothing_writes_no_row(settings, make):
    client = make([api_error(anthropic.InternalServerError, 500)])
    assert parse_sse(ask(client).text)[-1][0] == "error"
    assert rows(client, AiUsage) == []


def test_refused_turn_is_billed_and_stores_no_messages(settings, make):
    client = make([message([text_block("no")], "refusal", **STEP1)])
    assert parse_sse(ask(client).text)[-1][1]["code"] == "refused"
    assert [u.cost_usd for u in rows(client, AiUsage)] == [STEP1_COST]
    assert rows(client, AiMessage) == []


def test_failed_turns_count_against_the_daily_cap(settings, make):
    seed(settings)
    client = make([tool_step(), api_error(anthropic.InternalServerError, 500)], ai_chat_daily_usd=0.02)
    ask(client)
    response = ask(client)
    assert response.status_code == 503 and response.json()["code"] == "budget_exhausted"
