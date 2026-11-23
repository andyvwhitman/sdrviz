"""Fakes for the AI API tests: a dummy client, scripted chat turns and digests. Nothing here reaches the network."""

import asyncio
import contextlib
import json
import threading
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.ai import chat, digest
from app.ai.pricing import Usage
from app.main import create_app
from app.queries import digest_input

from .conftest import PASSWORD

ADMIN_PASSWORD = "admin-password-1"
CITATIONS = [{"id": 41207, "time": "14:03", "freq": "amtk-k-tower", "label": "K TOWER", "verified": True}]


class DummyClient:
    async def close(self) -> None:
        pass


def full_turn(text: str = "Hello [rec:41207]", tokens: int = 1000) -> list[chat.ChatEvent]:
    """The events of a turn that searches once and answers."""
    messages = [
        {"role": "user", "content": "question"},
        {"role": "system", "content": "It is 14:07 Eastern."},
        {
            "role": "assistant",
            "content": [
                {"type": "thinking", "thinking": "hm", "signature": "s"},
                {"type": "tool_use", "id": "t1", "name": "search_transcripts", "input": {}},
            ],
        },
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]},
        {"role": "assistant", "content": [{"type": "text", "text": text}]},
    ]
    return [
        chat.ChatEvent("status", {"tool": "search_transcripts", "label": "SEARCHING TRANSCRIPTS"}),
        chat.ChatEvent("text", {"delta": "Hello "}),
        chat.ChatEvent("text", {"delta": "[rec:41207]"}),
        chat.ChatEvent("citations", {"items": CITATIONS}),
        chat.ChatEvent(
            "done",
            {
                "stop_reason": "end_turn",
                "new_messages": messages,
                "usage": Usage("claude-opus-5-5", input_tokens=tokens, output_tokens=tokens),
                "citations": CITATIONS,
            },
        ),
    ]


class ScriptedTurns:
    """Replaces chat.run_turn: yields the scripted events and remembers what the router passed in."""

    def __init__(self):
        self.events = full_turn()
        self.calls: list[dict] = []
        self.started = threading.Event()
        self.gate: threading.Event | None = None  # when set, the turn waits for it

    async def __call__(self, client, settings, history, user_text, now, execute_tool, on_usage=None):
        self.on_usage = on_usage
        self.calls.append({"history": history, "text": user_text, "now": now})
        self.started.set()
        while self.gate is not None and not self.gate.is_set():
            await asyncio.sleep(0.01)
        for event in self.events:
            yield event


@pytest.fixture
def turns(monkeypatch) -> ScriptedTurns:
    scripted = ScriptedTurns()
    monkeypatch.setattr(chat, "run_turn", scripted)
    return scripted


@contextlib.contextmanager
def make_client(settings, password: str = PASSWORD, *, key: bool = True, **overrides):
    """A logged-in client on an app whose AI service has a dummy client (or none, with key=False)."""
    settings = settings.model_copy(update={"admin_password": ADMIN_PASSWORD, **overrides})
    with TestClient(create_app(settings)) as test_client:
        assert test_client.post("/api/auth/login", json={"password": password}).status_code == 204
        if key:
            test_client.app.state.rt.ai.client = DummyClient()
        yield test_client


@pytest.fixture
def viewer(settings):
    with make_client(settings) as client:
        yield client


@pytest.fixture
def admin(settings):
    with make_client(settings, ADMIN_PASSWORD) as client:
        yield client


def parse_sse(text: str) -> list[tuple[str, dict]]:
    """[(event, data)] from a stream body; comment lines (": ping") are skipped."""
    events = []
    for block in text.strip().split("\n\n"):
        lines = [line for line in block.split("\n") if not line.startswith(":")]
        if not lines:
            continue
        assert lines[0].startswith("event: ") and lines[1].startswith("data: "), block
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


def ask(client: TestClient, text: str = "what was said?", conversation_id: str | None = None):
    return client.post("/api/ai/chat", json={"conversation_id": conversation_id, "text": text})


def fake_now(client: TestClient, when: datetime) -> None:
    client.app.state.rt.ai.now = lambda: when.astimezone(UTC)


# --- digest fakes --------------------------------------------------------------------------------------------------


def digest_data(used: int = 10, input_hash: str = "hash-a") -> dict:
    return {
        "window": {"hours": 1, "since": "x", "until": "y"},
        "stats": {
            "transmissions": 20, "with_text": 15, "noise": 1, "used": used, "omitted": 0, "pending": 0,
            "by_frequency": [],
        },
        "groups": [],
        "input_hash": input_hash,
    }


class FakeDigests:
    """Replaces build_digest_input and generate_digest and counts the calls."""

    def __init__(self, monkeypatch):
        self.data = digest_data()
        self.calls = 0
        self.fail = False
        self.delay = 0.0
        monkeypatch.setattr(digest_input, "build_digest_input", lambda session, hours, until: self.data)
        monkeypatch.setattr(digest, "generate_digest", self._generate)

    async def _generate(self, client, settings, data):
        self.calls += 1
        await asyncio.sleep(self.delay)
        if self.fail:
            raise digest.DigestFailed("invalid JSON")
        body = {
            "headline": "Slow order near CP Landover",
            "topics": [
                {
                    "title": "t", "summary": "s", "frequency_ids": ["amtk-k-tower"], "first_at": "a",
                    "last_at": "b", "recording_ids": [1], "confidence": "medium",
                    "recordings": [{"id": 1, "time": "14:03", "freq": "amtk-k-tower", "label": "K TOWER"}],
                }
            ],
            "quality_note": "ok",
        }
        usage = Usage("claude-opus-5-5", input_tokens=9000, output_tokens=2500)
        return digest.DigestResult(body, usage, "claude-opus-5-5")


@pytest.fixture
def digests(monkeypatch) -> FakeDigests:
    return FakeDigests(monkeypatch)
