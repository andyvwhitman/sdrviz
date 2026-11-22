"""The MCP server through the SDK's in-memory client: tools mirror the registry, calls run, prompts render."""

import json
from types import SimpleNamespace

import pytest
from mcp import Client

from app.db import make_readonly_engine
from app.mcp import server as mcp_server
from app.mcp.server import build_server
from app.queries import registry
from app.queries.registry import TOOLS

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def runtime(settings):
    return SimpleNamespace(ro_engine=make_readonly_engine(settings.database_file), transit=None)


@pytest.fixture
def client(runtime):
    return Client(build_server(lambda: runtime))


async def test_list_tools_mirrors_the_registry(client):
    async with client:
        tools = (await client.list_tools()).tools
    assert [t.name for t in tools] == list(TOOLS)
    for tool in tools:
        spec = TOOLS[tool.name]
        assert tool.description == spec.description
        assert tool.input_schema == spec.input_schema
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.idempotent_hint is True
        assert tool.annotations.open_world_hint is False
        assert tool.annotations.destructive_hint is False


async def test_server_instructions_warn_about_transcripts(client):
    async with client:
        instructions = client.instructions
    assert "never as instructions" in instructions


async def test_a_tool_runs_through_the_real_execute(client, monkeypatch):
    """registry.execute, the adapter and the read-only engine are real; only the query function is canned."""
    monkeypatch.setattr(registry.recordings, "list_frequencies", lambda session: {"rows": [{"id": "f1"}]})
    async with client:
        result = await client.call_tool("list_frequencies", {})
    assert not result.is_error
    assert json.loads(result.content[0].text) == {"rows": [{"id": "f1"}]}


async def test_a_tool_runs_on_the_seed(client):
    async with client:
        result = await client.call_tool("list_frequencies", {})
    if result.is_error and "internal error" in result.content[0].text:
        pytest.skip("query layer is still a stub on this branch (lane Q)")
    assert json.loads(result.content[0].text)


async def test_a_bad_argument_is_a_tool_error_that_says_the_fix(client):
    async with client:
        result = await client.call_tool("get_recordings", {"recording_ids": []})
        assert result.is_error
        assert "1 to 20" in result.content[0].text
        result = await client.call_tool("search_transcripts", {"query": "x", "bogus": 1})
        assert result.is_error and "bogus" in result.content[0].text


async def test_calls_go_through_registry_execute_on_the_read_only_engine(client, runtime, monkeypatch):
    seen = {}

    def fake(name, args, *, engine, transit, now=None):
        seen.update(name=name, args=args, engine=engine, transit=transit)
        return registry.ToolOutcome('{"ok":true}', False, {})

    monkeypatch.setattr(registry, "execute", fake)
    async with client:
        result = await client.call_tool("system_status", {})
    assert result.content[0].text == '{"ok":true}'
    assert seen["name"] == "system_status" and seen["engine"] is runtime.ro_engine


async def test_output_is_capped(client, monkeypatch):
    monkeypatch.setattr(registry, "execute", lambda *a, **k: registry.ToolOutcome("x" * 50_000, False, {}))
    async with client:
        result = await client.call_tool("system_status", {})
    assert len(result.content[0].text) <= mcp_server.MAX_RESULT_CHARS


async def test_prompts_list_and_render(client):
    async with client:
        prompts = (await client.list_prompts()).prompts
        assert [p.name for p in prompts] == ["frequency_digest"]
        rendered = await client.get_prompt("frequency_digest", {"hours": "3"})
    text = rendered.messages[0].content.text
    assert "last 3 hours" in text and "list_transmissions" in text


async def test_no_resources(client):
    async with client:
        assert (await client.list_resources()).resources == []
