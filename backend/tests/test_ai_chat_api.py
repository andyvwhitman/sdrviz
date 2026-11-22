"""POST /api/ai/chat (SSE) and the conversation endpoints, against a scripted engine (sprint 7, lane B)."""

import threading
from datetime import UTC, datetime, timedelta

from sqlmodel import select

from app.ai import prompts
from app.ai.chat import ChatEvent
from app.ai.models import AiConversation, AiMessage, AiUsage
from app.db import open_session

from .ai_helpers import admin, ask, full_turn, make_client, parse_sse, turns, viewer  # noqa: F401


def rows(client, model):
    with open_session(client.app.state.rt.db) as session:
        return session.exec(select(model)).all()


def test_full_turn_streams_in_order_with_sse_framing(viewer, turns):
    viewer.get("/api/ai/status")
    response = ask(viewer, "what was said at K tower?")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert response.text.endswith("\n\n") and response.text.startswith("event: start\ndata: {")
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["start", "status", "text", "text", "citations", "done"]
    start, status, text1, text2, citations, done = (data for _, data in events)
    assert start["restarted"] is False and start["title"] == "what was said at K tower?"
    assert len(start["conversation_id"]) == 32
    assert status == {"tool": "search_transcripts", "label": "SEARCHING TRANSCRIPTS"}
    assert text1["delta"] + text2["delta"] == "Hello [rec:41207]"
    assert citations["items"][0]["id"] == 41207
    assert done["stop_reason"] == "end_turn" and done["cost_usd"] == 0.024  # 1000 in at $4, 1000 out at $20 per MTok
    assert turns.calls[0]["text"] == "what was said at K tower?" and turns.calls[0]["history"] == []


def test_messages_persist_in_order_replay_and_display(viewer, turns):
    first = parse_sse(ask(viewer, "first question").text)[0][1]["conversation_id"]
    stored = sorted(rows(viewer, AiMessage), key=lambda m: m.seq)
    assert [m.seq for m in stored] == [0, 1, 2, 3, 4]
    assert [m.role for m in stored] == ["user", "system", "assistant", "user", "assistant"]
    assert stored[2].content[0]["type"] == "thinking"  # verbatim, thinking included
    assert stored[-1].citations[0]["id"] == 41207 and stored[2].citations is None
    usage = rows(viewer, AiUsage)
    assert len(usage) == 1 and usage[0].kind == "chat" and usage[0].conversation_id == first

    second = parse_sse(ask(viewer, "second question", first).text)
    assert second[0][1]["conversation_id"] == first and second[0][1]["restarted"] is False
    history = turns.calls[1]["history"]
    assert [m["role"] for m in history] == ["user", "system", "assistant", "user", "assistant"]
    assert history == [{"role": m.role, "content": m.content} for m in stored]
    assert [m.seq for m in sorted(rows(viewer, AiMessage), key=lambda m: m.seq)] == list(range(10))

    detail = viewer.get(f"/api/ai/conversations/{first}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert detail["messages"][0]["text"] == "question"
    assert detail["messages"][1]["text"] == "Hello [rec:41207]"
    assert detail["messages"][1]["citations"][0]["id"] == 41207
    listed = viewer.get("/api/ai/conversations").json()
    assert [(c["id"], c["turns"], c["title"]) for c in listed] == [(first, 2, "first question")]


def test_another_browser_cannot_list_read_or_delete(viewer, settings, turns):
    mine = parse_sse(ask(viewer).text)[0][1]["conversation_id"]
    with make_client(settings) as other:  # same role, a different cookie, so a different browser id
        other.get("/api/ai/status")
        assert other.get("/api/ai/conversations").json() == []
        assert other.get(f"/api/ai/conversations/{mine}").status_code == 404
        assert other.delete(f"/api/ai/conversations/{mine}").status_code == 404
        response = ask(other, conversation_id=mine)
        assert response.status_code == 404 and response.json()["code"] == "not_found"
    assert viewer.get(f"/api/ai/conversations/{mine}").status_code == 200
    assert viewer.delete(f"/api/ai/conversations/{mine}").status_code == 204
    assert viewer.get(f"/api/ai/conversations/{mine}").status_code == 404
    assert rows(viewer, AiMessage) == [] and rows(viewer, AiConversation) == []
    assert len(rows(viewer, AiUsage)) == 1  # spend is not erased with the conversation


def test_21st_question_in_an_hour_is_429(viewer, turns):
    viewer.get("/api/ai/status")
    for _ in range(20):
        assert ask(viewer).status_code == 200
    response = ask(viewer)
    assert response.status_code == 429 and response.json()["code"] == "rate_limited"
    assert 3000 < int(response.headers["retry-after"]) <= 3601
    assert len(turns.calls) == 20


def test_second_concurrent_question_is_busy(viewer, turns):
    viewer.get("/api/ai/status")
    turns.gate = threading.Event()
    first = threading.Thread(target=lambda: ask(viewer, "slow"))
    first.start()
    try:
        assert turns.started.wait(5)
        response = ask(viewer, "impatient")
        assert response.status_code == 409 and response.json()["code"] == "busy"
    finally:
        turns.gate.set()
        first.join(10)
    assert ask(viewer, "after").status_code == 200  # released: the stream's `done` already means free


def test_turn_31_is_conversation_full(settings, turns):
    with make_client(settings, ai_conversation_max_turns=3) as client:
        conversation = parse_sse(ask(client).text)[0][1]["conversation_id"]
        for _ in range(2):
            ask(client, conversation_id=conversation)
        response = ask(client, conversation_id=conversation)
        assert response.status_code == 409 and response.json()["code"] == "conversation_full"
        assert len(turns.calls) == 3


def test_default_turn_cap_is_30(settings):
    assert settings.ai_conversation_max_turns == 30 and settings.ai_chat_per_hour == 20


def test_error_event_persists_nothing(viewer, turns):
    turns.events = [
        ChatEvent("text", {"delta": "Hel"}),
        ChatEvent("error", {"code": "upstream_busy", "message": "Claude is busy."}),
    ]
    events = parse_sse(ask(viewer).text)
    assert [name for name, _ in events] == ["start", "text", "error"]
    assert events[-1][1] == {"code": "upstream_busy", "message": "Claude is busy."}
    assert rows(viewer, AiConversation) == [] and rows(viewer, AiMessage) == [] and rows(viewer, AiUsage) == []
    assert viewer.get("/api/ai/conversations").json() == []
    assert ask(viewer).status_code == 200  # the browser is free again


def test_engine_crash_becomes_an_error_event(viewer, turns):
    turns.events = [ChatEvent("text", {"delta": "x"})]  # ends without done or error
    events = parse_sse(ask(viewer).text)
    assert events[-1][0] == "error" and events[-1][1]["code"] == "upstream_error"
    assert rows(viewer, AiConversation) == []


def test_changed_prompt_version_starts_a_new_conversation(viewer, turns, monkeypatch):
    first = parse_sse(ask(viewer).text)[0][1]["conversation_id"]
    monkeypatch.setattr(prompts, "PROMPT_VERSION", "2099-01-01.1")
    start = parse_sse(ask(viewer, "again", first).text)[0][1]
    assert start["restarted"] is True and start["conversation_id"] != first
    assert turns.calls[1]["history"] == []
    assert len(viewer.get("/api/ai/conversations").json()) == 2


def test_old_conversations_are_deleted_on_the_next_create(viewer, turns):
    old = parse_sse(ask(viewer, "old one").text)[0][1]["conversation_id"]
    assert len(viewer.get("/api/ai/conversations").json()) == 1
    later = datetime.now(UTC) + timedelta(days=31)
    viewer.app.state.rt.ai.now = lambda: later
    current = parse_sse(ask(viewer, "new one").text)[0][1]["conversation_id"]
    ids = [c["id"] for c in viewer.get("/api/ai/conversations").json()]
    assert ids == [current] and old not in ids
    assert {m.conversation_id for m in rows(viewer, AiMessage)} == {current}


def test_2001_characters_is_422(viewer, turns):
    assert ask(viewer, "x" * 2001).status_code == 422
    assert ask(viewer, "   ").status_code == 422
    assert ask(viewer, "x" * 2000).status_code == 200


def test_heartbeat_comment_while_the_turn_is_quiet(viewer, turns, monkeypatch):
    from app.routers import ai as router

    monkeypatch.setattr(router, "HEARTBEAT_S", 0.05)
    turns.gate = threading.Event()
    threading.Timer(0.3, turns.gate.set).start()
    body = ask(viewer).text
    assert ": ping\n\n" in body
    assert [name for name, _ in parse_sse(body)][-1] == "done"


def test_a_browser_that_leaves_still_gets_its_answer_stored(viewer, turns):
    """The turn runs in its own task: what was paid for is recorded even if nobody reads the stream."""
    viewer.get("/api/ai/status")
    response = ask(viewer)
    assert response.status_code == 200
    assert len(rows(viewer, AiUsage)) == 1


def test_admin_chats_too(admin, turns):
    assert [n for n, _ in parse_sse(ask(admin).text)][-1] == "done"
    assert rows(admin, AiConversation)[0].role == "admin"
    assert full_turn()  # the fake is reusable
