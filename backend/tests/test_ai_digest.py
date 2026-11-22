"""The digest call against a scripted fake client."""

import asyncio
import json

import anthropic
import pytest

from app.ai.digest import DIGEST_SCHEMA, DigestFailed, generate_digest
from app.config import Settings

from .fake_claude import FakeClaude, api_error, message, text_block

DIGEST_INPUT = {
    "window": {"hours": 1, "since": "2026-11-22T13:05:00-05:00", "until": "2026-11-22T14:05:00-05:00"},
    "stats": {"transmissions": 40, "used": 4, "omitted": 0, "pending": 0, "by_frequency": []},
    "groups": [
        {
            "freq": "amtk-k-tower",
            "label": "K TOWER",
            "use": "terminal",
            "rows": [{"id": 10, "t": "13:10", "text": "train held"}, {"id": 11, "t": "13:12", "text": "ok", "x": 3}],
        },
        {"freq": "marc-ops", "label": "MARC OPS", "use": "ops", "rows": [{"id": 20, "t": "13:20", "text": "x"}] * 2},
    ],
}


DIGEST_INPUT["recordings"] = [
    {"id": i, "time": f"2026-11-22T13:{i:02d}:00-05:00", "freq": f, "label": f.upper()}
    for i, f in ((10, "amtk-k-tower"), (11, "amtk-k-tower"), (20, "marc-ops"))
]


def topic(**overrides) -> dict:
    base = {
        "title": "Held train",
        "summary": "A train was held.",
        "frequency_ids": ["amtk-k-tower"],
        "first_at": "2026-11-22T13:10:00-05:00",
        "last_at": "2026-11-22T13:12:00-05:00",
        "recording_ids": [10, 11],
        "confidence": "medium",
    }
    return base | overrides


def body(**overrides) -> dict:
    return {"headline": "A held train.", "topics": [topic()], "quality_note": ""} | overrides


def run(fake, digest_input=DIGEST_INPUT, **settings):
    return asyncio.run(generate_digest(fake, Settings(**settings), digest_input))


def reply(payload, stop_reason="end_turn", **kw):
    return message([text_block(payload if isinstance(payload, str) else json.dumps(payload))], stop_reason, **kw)


def test_happy_path_and_request_shape():
    fake = FakeClaude([reply(body(), input_tokens=5000, output_tokens=800, cache_read=2000)])
    result = run(fake)
    assert result.body == {**body(), "topics": [topic() | {"recordings": DIGEST_INPUT["recordings"][:2]}]}
    assert result.model == "claude-opus-5-5"
    assert result.usage.input_tokens == 5000 and result.usage.cache_read_tokens == 2000
    assert result.usage.cost_usd == pytest.approx((5000 * 4 + 800 * 20 + 2000 * 0.2) / 1e6)

    assert fake.calls == ["create"]
    request = fake.requests[0]
    assert request["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": DIGEST_SCHEMA},
    }
    assert request["betas"] == ["server-side-fallback-2026-07-01"] and request["fallbacks"] == "default"
    assert "tools" not in request and "tool_choice" not in request and "thinking" not in request
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    sent = json.loads(request["messages"][0]["content"])
    assert sent == {k: DIGEST_INPUT[k] for k in ("window", "stats", "groups")}
    assert "recordings" not in request["messages"][0]["content"]
    assert request["messages"][-1]["role"] == "user"  # no prefill


def test_schema_is_strict_everywhere():
    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert sorted(node["required"]) == sorted(node["properties"])
            for key in ("minimum", "maximum", "format"):
                assert key not in node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(DIGEST_SCHEMA)
    assert list(DIGEST_SCHEMA["properties"]) == ["headline", "topics", "quality_note"]


def test_ids_outside_the_input_are_dropped():
    payload = body(topics=[topic(recording_ids=[10, 999, 20], frequency_ids=["amtk-k-tower", "made-up"])])
    result = run(FakeClaude([reply(payload)]))
    assert result.body["topics"][0]["recording_ids"] == [10, 20]
    assert [r["id"] for r in result.body["topics"][0]["recordings"]] == [10, 20]
    assert result.body["topics"][0]["frequency_ids"] == ["amtk-k-tower"]


def test_quiet_window_makes_no_call():
    quiet = DIGEST_INPUT | {"stats": {"used": 2}, "groups": []}
    fake = FakeClaude([])
    result = run(fake, quiet)
    assert fake.requests == []
    assert result.body == {"headline": "Quiet: 2 usable transmissions", "topics": [], "quality_note": ""}
    assert result.usage.cost_usd == 0 and result.model == "claude-opus-5-5"


@pytest.mark.parametrize(
    ("script", "fragment"),
    [
        (reply(body(), "refusal"), "refusal"),
        (reply(body(), "max_tokens"), "max_tokens"),
        (reply("{not json"), "invalid JSON"),
        (reply("[]"), "schema"),
        (reply({"headline": "x", "topics": []}), "schema"),  # quality_note missing
        (reply(body(topics=[topic(confidence="certain")])), "schema"),
        (reply(body() | {"extra": 1}), "schema"),
        (message([]), "no text"),
        (api_error(anthropic.RateLimitError, 429), "upstream_busy"),
        (api_error(anthropic.AuthenticationError, 401), "bad_api_key"),
    ],
)
def test_failures_raise_digest_failed(script, fragment):
    with pytest.raises(DigestFailed, match=fragment):
        run(FakeClaude([script]))


def test_digest_model_and_effort_come_from_settings_and_haiku_has_no_fallback():
    fake = FakeClaude([reply(body())])
    result = run(fake, ai_digest_model="claude-haiku-5-5", ai_digest_effort="medium")
    request = fake.requests[0]
    assert request["model"] == "claude-haiku-5-5" and request["output_config"]["effort"] == "medium"
    assert "fallbacks" not in request and "betas" not in request
    assert result.model == "claude-haiku-5-5"


def test_topic_recordings_follow_recording_ids_order_and_are_not_sent_to_the_model():
    payload = body(topics=[topic(recording_ids=[20, 10, 999]), topic(recording_ids=[])])
    fake = FakeClaude([reply(payload)])
    result = run(fake)
    by_id = {r["id"]: r for r in DIGEST_INPUT["recordings"]}
    first, second = result.body["topics"]
    assert first["recording_ids"] == [20, 10]
    assert first["recordings"] == [by_id[20], by_id[10]]
    assert second["recordings"] == []
    assert "recordings" not in json.dumps(fake.requests[0]["messages"])
    assert "recordings" not in json.dumps(fake.requests[0]["output_config"]["format"]["schema"])
