"""The chat tool loop against a scripted fake client: no network, no database."""

import asyncio
import json
from datetime import UTC, datetime

import anthropic
import pytest

from app.ai import prompts
from app.ai.chat import ChatEvent, check_citations, replay_content, run_turn
from app.ai.tools import anthropic_tools
from app.config import Settings
from app.queries.registry import ToolOutcome

from .fake_claude import (
    FakeClaude,
    api_error,
    connection_error,
    message,
    text_block,
    thinking_block,
    tool_use_block,
)

NOW = datetime(2026, 11, 22, 19, 5, tzinfo=UTC)  # 14:05 EST
ROW = {"time": "2026-11-22T14:03:22-05:00", "freq": "amtk-k-tower", "label": "K TOWER"}


def make_settings(**overrides) -> Settings:
    return Settings(**{"ai_model": "claude-opus-5-5", **overrides})


class Tools:
    """A fake `execute_tool` that records calls and returns canned outcomes by tool name."""

    def __init__(self, outcomes: dict[str, ToolOutcome] | None = None):
        self.calls: list[tuple[str, dict]] = []
        self.outcomes = outcomes or {}

    async def __call__(self, name: str, args: dict) -> ToolOutcome:
        self.calls.append((name, args))
        return self.outcomes.get(name, ToolOutcome("{}", False, {}))


def rows_outcome(*ids: int) -> ToolOutcome:
    rows = [{"id": i, **ROW, "text": "clear signal"} for i in ids]
    return ToolOutcome(json.dumps({"count": len(rows), "rows": rows}), False, {i: dict(ROW) for i in ids})


def run(fake, settings=None, history=None, text="what was said?", tools=None) -> list[ChatEvent]:
    async def go():
        return [
            event
            async for event in run_turn(fake, settings or make_settings(), history or [], text, NOW, tools or Tools())
        ]

    return asyncio.run(go())


def kinds(events) -> list[str]:
    return [e.kind for e in events]


def test_plain_answer():
    fake = FakeClaude([message([text_block("Quiet night.")])])
    events = run(fake)
    assert kinds(events) == ["text", "text", "done"]
    assert "".join(e.data["delta"] for e in events if e.kind == "text") == "Quiet night."
    done = events[-1].data
    assert done["stop_reason"] == "end_turn" and done["citations"] == []
    assert [m["role"] for m in done["new_messages"]] == ["user", "system", "assistant"]
    assert done["new_messages"][0] == {"role": "user", "content": "what was said?"}
    assert done["new_messages"][1]["content"] == "Current local time: Sunday 2026-11-22 14:05 EST (America/New_York)."
    assert done["new_messages"][2]["content"] == [{"type": "text", "text": "Quiet night.", "citations": None}]
    assert done["usage"].input_tokens == 100 and done["usage"].output_tokens == 50


def test_tool_round_trip_and_request_shape():
    search = tool_use_block("toolu_1", "search_transcripts", {"query": "clear"})
    fake = FakeClaude(
        [
            message([thinking_block(), text_block("Searching. "), search], "tool_use", cache_write=3000),
            message([text_block("Found it [rec:41207].")], cache_read=3000),
        ]
    )
    tools = Tools({"search_transcripts": rows_outcome(41207)})
    events = run(fake, tools=tools)

    assert tools.calls == [("search_transcripts", {"query": "clear"})]
    assert kinds(events)[0] == "text"
    status = [e for e in events if e.kind == "status"]
    assert status[0].data == {"tool": "search_transcripts", "label": "SEARCHING TRANSCRIPTS"}
    assert kinds(events)[-2:] == ["citations", "done"]
    citation = {"id": 41207, **ROW, "verified": True}
    assert events[-2].data == {"items": [citation]}

    done = events[-1].data
    assert [m["role"] for m in done["new_messages"]] == ["user", "system", "assistant", "user", "assistant"]
    assistant = done["new_messages"][2]["content"]
    assert [b["type"] for b in assistant] == ["thinking", "text", "tool_use"]  # verbatim, thinking kept
    assert assistant[0]["signature"] == "sig-1"
    result = done["new_messages"][3]["content"]
    assert result == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": tools.outcomes["search_transcripts"].text}
    ]
    assert done["citations"] == [citation]
    assert done["usage"].cache_write_tokens == 3000 and done["usage"].cache_read_tokens == 3000

    first, second = fake.requests
    assert first["model"] == "claude-opus-5-5"
    assert first["output_config"] == {"effort": "medium"}
    assert first["tools"] == anthropic_tools()
    assert [t["name"] for t in first["tools"]] == sorted(t["name"] for t in first["tools"])
    assert all(t["strict"] is True for t in first["tools"])
    assert first["system"] == [{"type": "text", "text": prompts.SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
    assert first["cache_control"] == {"type": "ephemeral"}
    assert first["betas"] == ["server-side-fallback-2026-07-01"] and first["fallbacks"] == "default"
    for forbidden in ("tool_choice", "thinking", "temperature", "top_p", "top_k"):
        assert forbidden not in first
    assert first["messages"][-1]["role"] == "system" and first["messages"][-2]["role"] == "user"
    assert not any(m["role"] == "assistant" and m is first["messages"][-1] for m in first["messages"])
    # the second step replays the first request's messages as an unchanged prefix
    assert second["messages"][: len(first["messages"])] == first["messages"]
    assert second["messages"][-2:] == done["new_messages"][2:4]


def test_parallel_tools_answered_in_one_user_message():
    fake = FakeClaude(
        [
            message(
                [
                    tool_use_block("a", "search_transcripts", {"query": "x"}),
                    tool_use_block("b", "list_frequencies", {}),
                    tool_use_block("c", "activity_stats", {"since": "3h"}),
                ],
                "tool_use",
            ),
            message([text_block("ok")]),
        ]
    )
    tools = Tools({"search_transcripts": rows_outcome(1)})
    events = run(fake, tools=tools)
    assert [c[0] for c in tools.calls] == ["search_transcripts", "list_frequencies", "activity_stats"]
    assert [e.data["tool"] for e in events if e.kind == "status"] == [
        "search_transcripts",
        "list_frequencies",
        "activity_stats",
    ]
    new = events[-1].data["new_messages"]
    assert [m["role"] for m in new] == ["user", "system", "assistant", "user", "assistant"]
    assert [r["tool_use_id"] for r in new[3]["content"]] == ["a", "b", "c"]
    assert len(fake.requests) == 2


def test_tool_errors_become_is_error_results():
    class Broken(Tools):
        async def __call__(self, name, args):
            if name == "boom":
                raise RuntimeError("secret detail")
            return ToolOutcome("window too long: use 24h or less", True, {})

    fake = FakeClaude(
        [
            message(
                [tool_use_block("a", "list_transmissions", {}), tool_use_block("b", "boom", {})],
                "tool_use",
            ),
            message([text_block("sorry")]),
        ]
    )
    new = run(fake, tools=Broken())[-1].data["new_messages"]
    assert new[3]["content"] == [
        {"type": "tool_result", "tool_use_id": "a", "content": "window too long: use 24h or less", "is_error": True},
        {"type": "tool_result", "tool_use_id": "b", "content": "internal error in boom", "is_error": True},
    ]


def test_refusal_stops_before_any_tool_runs():
    tools = Tools()
    fake = FakeClaude([message([tool_use_block("a", "search_transcripts", {"query": "x"})], "refusal")])
    events = run(fake, tools=tools)
    assert kinds(events) == ["status", "error"]
    assert events[-1].data["code"] == "refused"
    assert tools.calls == []


def test_max_tokens_is_truncated_and_runs_no_tool():
    tools = Tools()
    fake = FakeClaude([message([tool_use_block("a", "search_transcripts", {"query": "x"})], "max_tokens")])
    events = run(fake, tools=tools)
    assert events[-1].kind == "error" and events[-1].data["code"] == "truncated"
    assert tools.calls == [] and "done" not in kinds(events)


def test_step_cap_ends_with_max_steps_and_a_replayable_history():
    def step(i):
        return message([tool_use_block(f"t{i}", "search_transcripts", {"query": "x"})], "tool_use")

    fake = FakeClaude([step(1), step(2), step(3)])
    tools = Tools()
    events = run(fake, settings=make_settings(ai_max_tool_steps=3), tools=tools)
    done = events[-1].data
    assert done["stop_reason"] == "max_steps"
    assert len(fake.requests) == 3 and len(tools.calls) == 2  # the third step's call is answered, not run
    last = done["new_messages"][-1]
    assert last["role"] == "user" and last["content"][0]["is_error"] is True
    assert last["content"][0]["tool_use_id"] == "t3"


def test_budget_cap_ends_with_max_cost():
    big = message(
        [tool_use_block("t1", "search_transcripts", {"query": "x"})], "tool_use", input_tokens=100_000, output_tokens=0
    )  # 100k tokens at $4/MTok = $0.40
    fake = FakeClaude([big, big])
    tools = Tools()
    events = run(fake, settings=make_settings(ai_question_max_usd=0.30), tools=tools)
    done = events[-1].data
    assert done["stop_reason"] == "max_cost"
    assert len(fake.requests) == 1 and tools.calls == []
    assert done["new_messages"][-1]["content"][0]["is_error"] is True
    assert done["usage"].cost_usd == pytest.approx(0.40)


def test_citations_are_verified_against_tool_results():
    fake = FakeClaude(
        [
            message([tool_use_block("a", "search_transcripts", {"query": "x"})], "tool_use"),
            message([text_block("See [rec:100], [rec:100@14:03:22] and [rec:999]. Also [rec:200].")]),
        ]
    )
    events = run(fake, tools=Tools({"search_transcripts": rows_outcome(100, 200)}))
    items = events[-1].data["citations"]
    assert [(i["id"], i["verified"]) for i in items] == [(100, True), (999, False), (200, True)]
    assert items[1] == {"id": 999, "time": None, "freq": None, "label": None, "verified": False}
    assert events[-2].kind == "citations"


def test_citations_from_earlier_turns_are_verified():
    history = [
        {"role": "user", "content": "q"},
        {"role": "system", "content": "t"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "a", "name": "x", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": rows_outcome(77).text}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ok [rec:77]"}]},
    ]
    events = run(FakeClaude([message([text_block("Again [rec:77].")])]), history=history)
    assert events[-1].data["citations"] == [{"id": 77, **ROW, "verified": True}]


def test_check_citations_without_markers():
    assert check_citations("nothing here", {1: ROW}) == []


def test_history_is_replayed_byte_identical_and_append_only():
    history = [
        {"role": "user", "content": "first"},
        {"role": "system", "content": "Current local time: earlier"},
        {
            "role": "assistant",
            "content": [{"type": "thinking", "thinking": "", "signature": "abc=="}, {"type": "text", "text": "A"}],
        },
    ]
    snapshot = json.dumps(history)
    fake = FakeClaude([message([text_block("B")])])
    run(fake, history=history, text="second")
    sent = fake.requests[0]["messages"]
    assert json.dumps(sent[: len(history)]) == snapshot
    assert json.dumps(history) == snapshot  # the caller's list is untouched
    assert [m["role"] for m in sent[len(history) :]] == ["user", "system"]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (api_error(anthropic.AuthenticationError, 401), "bad_api_key"),
        (api_error(anthropic.PermissionDeniedError, 403), "bad_api_key"),
        (api_error(anthropic.RateLimitError, 429), "upstream_busy"),
        (api_error(anthropic.OverloadedError, 529), "upstream_busy"),
        (api_error(anthropic.InternalServerError, 500), "upstream_error"),
        (api_error(anthropic.BadRequestError, 400), "upstream_error"),
        (connection_error(), "upstream_error"),
        (ValueError("bad json"), "upstream_error"),
    ],
)
def test_sdk_errors_map_to_error_events(error, code):
    events = run(FakeClaude([error]))
    assert kinds(events) == ["error"]
    assert events[0].data["code"] == code
    assert "boom" not in events[0].data["message"]  # upstream text never reaches the browser


def test_error_after_a_tool_step_is_still_one_error_and_no_done():
    fake = FakeClaude(
        [
            message([tool_use_block("a", "search_transcripts", {"query": "x"})], "tool_use"),
            api_error(anthropic.RateLimitError, 429),
        ]
    )
    events = run(fake)
    assert kinds(events).count("error") == 1 and "done" not in kinds(events)


def test_haiku_gets_no_fallback():
    fake = FakeClaude([message([text_block("hi")])])
    run(fake, settings=make_settings(ai_model="claude-haiku-5-5", ai_chat_effort="low"))
    request = fake.requests[0]
    assert "fallbacks" not in request and "betas" not in request
    assert request["model"] == "claude-haiku-5-5" and request["output_config"] == {"effort": "low"}


def test_fallback_blocks_are_echoed_per_the_skill():
    blocks = [
        {"type": "thinking", "thinking": "", "signature": "old"},
        {"type": "text", "text": "partial"},
        {"type": "tool_use", "id": "x", "name": "n", "input": {}},
        {"type": "fallback", "from": {"model": "a"}, "to": {"model": "b"}},
        {"type": "thinking", "thinking": "", "signature": "new"},
        {"type": "text", "text": "rest"},
    ]
    assert [b["type"] for b in replay_content(blocks)] == ["text", "fallback", "thinking", "text"]


def test_system_prompt_is_identical_across_times_and_has_no_per_user_text():
    fake = FakeClaude([message([text_block("a")]), message([text_block("b")])])
    run(fake)
    asyncio.run(_other_time(fake))
    assert fake.requests[0]["system"] == fake.requests[1]["system"]
    assert fake.requests[0]["tools"] == fake.requests[1]["tools"]
    assert "2026" not in prompts.SYSTEM_PROMPT


async def _other_time(fake):
    later = datetime(2027, 1, 2, 3, 4, tzinfo=UTC)
    async for _ in run_turn(fake, make_settings(), [], "again", later, Tools()):
        pass
