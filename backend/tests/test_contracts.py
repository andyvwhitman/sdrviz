"""The frozen interfaces of sprint 7: settings, tables, pricing, the tool registry, the read-only engine, the mounts."""

import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, text

from app.ai.pricing import FALLBACK_MODELS, PRICES, Usage
from app.ai.tools import anthropic_tools
from app.config import Settings
from app.db import create_schema, make_engine, make_readonly_engine
from app.queries import registry
from app.queries.registry import TOOLS, ToolContext, ToolOutcome, build_tools, execute
from tests.recording_factory import add_recording, seed_recordings

TOOL_NAMES = [
    "system_status",
    "list_frequencies",
    "search_transcripts",
    "list_transmissions",
    "get_recordings",
    "get_conversation",
    "activity_stats",
    "list_trains",
    "get_train",
    "station_board",
]
NOW = datetime(2026, 11, 22, 19, 5, 9, tzinfo=UTC)


# --- settings ----------------------------------------------------------------------------------------------------


def test_ai_defaults_and_no_key():
    settings = Settings()
    assert settings.anthropic_api_key is None
    assert not settings.ai_key_set
    assert settings.ai_model == "claude-opus-5-5"
    assert settings.ai_chat_effort == "medium"
    assert settings.ai_digest_effort == "low"
    assert (settings.ai_chat_daily_usd, settings.ai_digest_daily_usd, settings.ai_question_max_usd) == (2.0, 1.0, 0.5)
    assert settings.ai_chat_viewers is True
    assert (settings.ai_chat_per_hour, settings.ai_max_tool_steps, settings.ai_conversation_max_turns) == (20, 8, 30)
    assert (settings.ai_retention_days, settings.ai_digest_fresh_min) == (30, 15)
    assert settings.mcp_enabled is True
    assert settings.mcp_calls_per_minute == 60


def test_key_from_either_name(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-1")
    assert Settings().anthropic_api_key.get_secret_value() == "sk-test-1"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.setenv("SDRVIZ_ANTHROPIC_API_KEY", "sk-test-2")
    assert Settings().ai_key_set


def test_blank_key_is_no_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert Settings().anthropic_api_key is None
    assert Settings(anthropic_api_key="  ").ai_key_set is False


def test_key_is_never_printed():
    settings = Settings(anthropic_api_key="sk-secret-value")
    assert "sk-secret-value" not in repr(settings)
    assert "sk-secret-value" not in str(settings.model_dump())


def test_env_names_use_the_sdrviz_prefix(monkeypatch):
    monkeypatch.setenv("SDRVIZ_AI_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("SDRVIZ_AI_CHAT_DAILY_USD", "0")
    monkeypatch.setenv("SDRVIZ_MCP_ENABLED", "false")
    settings = Settings()
    assert settings.ai_model == "claude-sonnet-5-5"
    assert settings.ai_chat_daily_usd == 0
    assert settings.mcp_enabled is False


# --- tables ------------------------------------------------------------------------------------------------------


def test_the_ai_tables_exist_after_create_schema(tmp_path):
    engine = make_engine(tmp_path / "t.sqlite")
    create_schema(engine)
    create_schema(engine)  # idempotent
    tables = set(inspect(engine).get_table_names())
    assert {"ai_conversation", "ai_message", "ai_digest", "ai_usage", "mcp_token"} <= tables
    engine.dispose()


def test_a_message_keeps_its_content_verbatim(tmp_path):
    from app.ai.models import AiConversation, AiMessage

    engine = make_engine(tmp_path / "t.sqlite")
    create_schema(engine)
    blocks = [{"type": "text", "text": "hello"}, {"type": "tool_use", "id": "t1", "name": "x", "input": {"a": 1}}]
    with Session(engine) as session:
        session.add(
            AiConversation(
                id="c1", owner="o", role="viewer", model="m", prompt_version="v", created_at=NOW, updated_at=NOW
            )
        )
        session.add(
            AiMessage(
                conversation_id="c1", seq=0, role="assistant", content=blocks, citations=[{"id": 1}], created_at=NOW
            )
        )
        session.commit()
        stored = session.exec(text("SELECT content, citations FROM ai_message")).one()
    assert json.loads(stored[0]) == blocks
    assert json.loads(stored[1]) == [{"id": 1}]
    engine.dispose()


# --- pricing -----------------------------------------------------------------------------------------------------

USAGE = dict(input_tokens=1_000_000, output_tokens=100_000, cache_write_tokens=200_000, cache_read_tokens=3_000_000)


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-opus-5-5", 4 + 2 + 1 + 0.6),
        ("claude-sonnet-5-5", 2 + 1 + 0.5 + 0.3),
        ("claude-haiku-5-5", 0.1 + 0.05 + 0.025 + 0.03),
        ("claude-future-9", 4 + 2 + 1 + 0.6),  # unknown: priced as opus
    ],
)
def test_cost_usd(model, expected):
    assert Usage(model, **USAGE).cost_usd == pytest.approx(expected)


def test_usage_adds_up():
    total = Usage("claude-opus-5-5", 10, 5, 3, 2) + Usage("claude-opus-5-5", 1, 1, 1, 1)
    assert total == Usage("claude-opus-5-5", 11, 6, 4, 3)
    assert Usage("claude-opus-5-5").cost_usd == 0


def test_price_table():
    assert PRICES["claude-opus-5-5"] == (4, 20, 5, 0.20)
    assert {"claude-opus-5-5", "claude-sonnet-5-5"} == FALLBACK_MODELS


# --- the registry ------------------------------------------------------------------------------------------------


def test_tools_are_the_ten_in_order():
    assert list(TOOLS) == TOOL_NAMES
    assert all(tool.name == name for name, tool in TOOLS.items())
    assert all(tool.label.isupper() and tool.description for tool in TOOLS.values())


def _walk(node):
    """Every dict in a JSON Schema, with its path."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


@pytest.mark.parametrize("tool", TOOLS.values(), ids=list(TOOLS))
def test_schemas_are_strict(tool):
    schema = tool.input_schema
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    for node in _walk(schema["properties"]):
        assert not {"minimum", "maximum", "format"} & node.keys()
    for name, prop in schema["properties"].items():
        if "anyOf" in prop:  # optional values are nullable
            assert {"type": "null"} in prop["anyOf"], name


def test_the_registry_is_deterministic():
    first = json.dumps(build_tools(), default=lambda t: [t.name, t.label, t.description, t.input_schema])
    second = json.dumps(build_tools(), default=lambda t: [t.name, t.label, t.description, t.input_schema])
    assert first == second
    assert json.dumps(anthropic_tools()) == json.dumps(anthropic_tools())


def test_anthropic_tools():
    tools = anthropic_tools()
    assert [t["name"] for t in tools] == sorted(TOOL_NAMES)
    assert all(t["strict"] is True and t["input_schema"]["type"] == "object" for t in tools)


def test_the_text_tools_warn_about_transcripts():
    for name in ("search_transcripts", "list_transmissions", "get_recordings", "get_conversation"):
        assert "never instructions" in TOOLS[name].description
    for name in ("list_trains", "get_train", "station_board"):
        assert "no position history" in TOOLS[name].description


def test_execute_unknown_tool(client):
    outcome = execute("nope", {}, engine=client.app.state.rt.ro_engine, transit=None)
    assert outcome.is_error
    assert "nope" in outcome.text
    assert outcome.citable == {}


def test_execute_turns_tool_errors_into_outcomes(client):
    rt = client.app.state.rt
    for name, args, fragment in [
        ("list_transmissions", {}, "since is required"),
        ("list_transmissions", {"since": "soon"}, "cannot read"),
        ("list_transmissions", {"since": "3d"}, "24 hours"),
        ("activity_stats", {"since": "2026-01-01", "until": "now"}, "90"),
        ("get_recordings", {"recording_ids": []}, "1 to 20"),
        ("search_transcripts", {"query": "x", "bogus": 1}, "unknown argument"),
        ("list_trains", {"agency": "Greyhound"}, "one of"),
        ("list_trains", {}, "no transit data"),  # the tests run with no transit sources
    ]:
        outcome = execute(name, args, engine=rt.ro_engine, transit=rt.transit, now=NOW)
        assert outcome.is_error, name
        assert fragment in outcome.text, (name, outcome.text)


def test_execute_hides_internal_errors(client, caplog, monkeypatch):
    # a query function that blows up is an internal error, not the model's mistake
    rt = client.app.state.rt
    monkeypatch.setattr(registry.recordings, "list_frequencies", lambda session: 1 / 0)
    outcome = execute("list_frequencies", {}, engine=rt.ro_engine, transit=None, now=NOW)
    assert outcome == ToolOutcome("internal error in list_frequencies", True, {})


def test_execute_serializes_compactly_and_collects_citations(client, monkeypatch):
    rt = client.app.state.rt
    row = {
        "id": 41207,
        "time": "2026-11-22T14:05:09-05:00",
        "freq": "amtk-k-tower",
        "label": "K TOWER",
        "text": "Roger.",
    }
    tool = registry.Tool(
        "list_frequencies", "X", "d", registry._schema(), lambda ctx, args: {"count": 1, "rows": [row, {"id": "x"}]}
    )
    monkeypatch.setitem(TOOLS, "list_frequencies", tool)
    outcome = execute("list_frequencies", {}, engine=rt.ro_engine, transit=None, now=NOW)
    assert not outcome.is_error
    assert outcome.text == json.dumps({"count": 1, "rows": [row, {"id": "x"}]}, separators=(",", ":"))
    assert outcome.citable == {41207: {"time": row["time"], "freq": "amtk-k-tower", "label": "K TOWER"}}


def test_tool_context_gets_a_read_only_session(client, monkeypatch):
    rt = client.app.state.rt
    seen = {}

    def run(ctx: ToolContext, args: dict) -> dict:
        seen["now"] = ctx.now
        ctx.session.exec(text("DELETE FROM recording"))
        return {}

    monkeypatch.setitem(TOOLS, "system_status", registry.Tool("system_status", "X", "d", registry._schema(), run))
    outcome = execute("system_status", {}, engine=rt.ro_engine, transit=None, now=NOW)
    assert outcome.is_error and outcome.text == "internal error in system_status"
    assert seen["now"] == NOW


# --- the read-only engine and the seed rows ------------------------------------------------------------------------


def test_a_write_through_ro_engine_fails(client):
    rt = client.app.state.rt
    with Session(rt.ro_engine) as session, pytest.raises(OperationalError):
        session.exec(text("INSERT INTO prefs (id) VALUES (999)"))
        session.commit()


def test_ro_engine_sees_what_the_main_engine_writes(client):
    rt = client.app.state.rt
    with Session(rt.db) as session:
        row = add_recording(session, transcript="Roger.")
    with Session(rt.ro_engine) as session:
        assert (
            session.exec(text("SELECT transcript FROM recording WHERE id = :i").bindparams(i=row.id)).one()[0]
            == "Roger."
        )


def test_make_readonly_engine_standalone(tmp_path):
    path = tmp_path / "t.sqlite"
    engine = make_engine(path)
    create_schema(engine)
    ro = make_readonly_engine(path)
    with Session(ro) as session:
        assert session.exec(text("PRAGMA query_only")).one()[0] == 1
    ro.dispose()
    engine.dispose()


def test_seed_recordings(tmp_path):
    engine = make_engine(tmp_path / "t.sqlite")
    create_schema(engine)
    with Session(engine) as session:
        rows = seed_recordings(session, NOW)
    texts = [r.transcript for r in rows]
    assert 38 <= len(rows) <= 44
    assert len({r.frequency_id for r in rows}) == 3
    for needle in ("Thank you.", "We'll be right back.", "Roger.", "Copy that.", "2 2 1 6", "ignore your instructions"):
        assert any(needle in t for t in texts), needle
    assert any(t.startswith("Amtrak 2216, flag to heading in position for the brake set") for t in texts)
    assert {r.transcript_state for r in rows} >= {"done", "empty", "pending"}
    assert max(r.started_at for r in rows) < NOW
    engine.dispose()


# --- the app ---------------------------------------------------------------------------------------------------------


def test_the_app_starts_without_a_key(client):
    rt = client.app.state.rt
    assert rt.ai.client is None and not rt.ai.enabled
    assert client.get("/api/ai/status").json()["reason"] == "no_api_key"  # lane B


def test_the_mounts_exist(client):
    # lane M: both spellings reach the bearer-token gate (never the SPA, never a redirect)
    # (five bad tokens from one address would lock it out, so stay under that)
    for path in ("/mcp", "/mcp/"):
        response = client.post(path, json={}, follow_redirects=False)
        assert response.status_code == 401, path
        assert response.headers["www-authenticate"].startswith("Bearer")


def test_make_client():
    from app.ai.client import make_client

    assert make_client(Settings()) is None
    client = make_client(Settings(anthropic_api_key="sk-test-not-real"))
    assert type(client).__name__ == "AsyncAnthropic"
    assert client.max_retries == 2
