"""/api/ai: status, chat (SSE), conversations and the digest (lane B). Frozen interface: sprint-7.md, Interface 6."""

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints

from ..ai import budget, chat, conversations, digests, prompts
from ..ai.models import AiUsage
from ..ai.pricing import Usage
from ..ai.service import AiError, AiService
from ..auth import ADMIN, CurrentRole
from ..db import open_session
from ..deps import RT
from ..queries import registry
from ..runtime import Runtime

log = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])

HEARTBEAT_S = 15.0  # a ": ping" comment this often keeps proxies from closing a quiet stream
Window = Literal[1, 3]


class ChatIn(BaseModel):
    conversation_id: str | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class DigestIn(BaseModel):
    window: Window


def _refusal(error: AiError) -> JSONResponse:
    return JSONResponse(
        {"detail": error.detail, "code": error.code}, status_code=error.status, headers=error.headers
    )


def _owner(request: Request) -> str:
    """The browser id: random, kept in the signed session cookie (there are no accounts)."""
    if "ai_owner" not in request.session:
        request.session["ai_owner"] = uuid.uuid4().hex
    return request.session["ai_owner"]


# --- status and usage -------------------------------------------------------------------------------------------


@router.get("/status")
def get_status(request: Request, rt: RT, role: CurrentRole) -> dict:
    _owner(request)  # the panel opens with this call: the browser gets its id before it first asks anything
    return rt.ai.status(is_admin=role == "admin")


@router.get("/usage", dependencies=[ADMIN])
def get_usage(rt: RT, days: Annotated[int, Query(ge=1, le=90)] = 14) -> dict:
    """Spend per local day (admin only); an addition to Interface 6."""
    now = rt.ai.now()
    with open_session(rt.db) as session:
        return {"days": budget.daily_totals(session, now - timedelta(days=days))}


# --- chat ---------------------------------------------------------------------------------------------------------


@dataclass
class Plan:
    """What one accepted question needs, worked out before the first byte."""

    conversation_id: str
    title: str
    restarted: bool
    history: list[dict]
    new_fields: dict | None  # set when the conversation is created by this turn
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)


def _prepare(rt: Runtime, body: ChatIn, owner: str, role: str) -> Plan:
    """Budget and conversation gates (sync, in a worker thread). Raises AiError."""
    svc, settings, now = rt.ai, rt.settings, rt.ai.now()
    with open_session(rt.db) as session:
        svc.refuse_if_budget_gone(
            budget.budget_reason(session, "chat", settings.ai_chat_daily_usd, now), "AI chat", now
        )
        conversation = None
        if body.conversation_id:
            conversation = conversations.get_owned(session, body.conversation_id, owner)
            if conversation is None:
                raise AiError(404, "not_found", "No such conversation.")
        restarted = False
        if conversation is not None:
            if (conversation.prompt_version, conversation.model) != (prompts.PROMPT_VERSION, settings.ai_model):
                conversation, restarted = None, True  # pinned to the prompt and model it began with
            elif conversation.turns >= settings.ai_conversation_max_turns:
                raise AiError(
                    409, "conversation_full", "This conversation has reached its limit. Start a new one."
                )
        if conversation is not None:
            past = conversations.history(session, conversation.id)
            return Plan(conversation.id, conversation.title, False, past, None)
        conversations.sweep(session, now.astimezone(UTC), settings.ai_retention_days)
        fields = conversations.new_fields(
            owner, role, body.text, settings.ai_model, prompts.PROMPT_VERSION, now.astimezone(UTC)
        )
        return Plan(fields["id"], fields["title"], restarted, [], fields)


def _usage_row(plan: Plan, usage: Usage, now: datetime) -> AiUsage:
    return AiUsage(
        at=now,
        kind="chat",
        model=usage.model,
        conversation_id=plan.conversation_id,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        cost_usd=usage.cost_usd,
    )


def _persist(rt: Runtime, plan: Plan, data: dict) -> float:
    """Store a finished turn and its usage row in one transaction. Returns the cost."""
    now = rt.ai.now().astimezone(UTC)
    usage = data["usage"]
    with open_session(rt.db) as session:
        conversations.store_turn(
            session, plan.conversation_id, plan.new_fields, data["new_messages"], data.get("citations"), now
        )
        session.add(_usage_row(plan, usage, now))
        session.commit()
    return usage.cost_usd


def _record_usage(rt: Runtime, plan: Plan, usage: Usage | None) -> None:
    """Decision 104: an error or an abandoned turn stores no messages but its billed usage still counts. A turn
    that was billed nothing writes no row."""
    if usage is None or not usage.cost_usd:
        return
    with open_session(rt.db) as session:
        session.add(_usage_row(plan, usage, rt.ai.now().astimezone(UTC)))
        session.commit()


async def _produce(rt: Runtime, plan: Plan, owner: str, text: str) -> None:
    """Runs the turn and puts (event, data) pairs on the queue, then None. It is its own task so that a browser that
    leaves does not lose the spend record or the stored answer; the turn is bounded by its step and cost limits."""
    svc: AiService = rt.ai
    put = plan.queue.put_nowait
    release = lambda: svc.in_flight.discard(owner)  # noqa: E731
    billed: list[Usage] = []  # the running total, newest last; written once, whichever way the turn ends
    settled = False  # the usage row is already written (done) or deliberately not wanted

    async def execute_tool(name: str, args: dict):
        return await asyncio.to_thread(
            registry.execute, name, args, engine=rt.ro_engine, transit=rt.transit, now=svc.now()
        )

    try:
        put(("start", {"conversation_id": plan.conversation_id, "title": plan.title, "restarted": plan.restarted}))
        sent_citations = False
        async for event in chat.run_turn(
            svc.client, rt.settings, plan.history, text, svc.now(), execute_tool, billed.append
        ):
            if event.kind == "done":
                cost = await asyncio.to_thread(_persist, rt, plan, event.data)
                settled = True  # _persist wrote the row in the same transaction as the messages
                release()  # before the client sees `done`, so its next question is not "busy"
                if not sent_citations and event.data.get("citations"):
                    put(("citations", {"items": event.data["citations"]}))
                put(("done", {"stop_reason": event.data["stop_reason"], "cost_usd": round(cost, 4)}))
                return
            if event.kind == "error":
                if event.data.get("code") == "bad_api_key":
                    svc.bad_key = True
                    log.error("Anthropic refused the API key: AI is off until restart")
                settled = True
                _record_usage(rt, plan, event.data.pop("usage", None) or (billed[-1] if billed else None))
                release()
                put(("error", event.data))
                return
            sent_citations = sent_citations or event.kind == "citations"
            put((event.kind, event.data))
        raise RuntimeError("the turn ended without done or error")
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("chat turn failed")
        release()
        put(("error", {"code": "upstream_error", "message": "Something went wrong answering that. Try again."}))
    finally:
        if not settled and billed:  # cancelled, crashed or ended without done or error
            try:
                _record_usage(rt, plan, billed[-1])
            except Exception:
                log.exception("could not record the usage of an abandoned chat turn")
        release()
        put(None)


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n".encode()


async def _stream(queue: asyncio.Queue):
    while True:
        try:
            item = await asyncio.wait_for(queue.get(), HEARTBEAT_S)
        except TimeoutError:
            yield b": ping\n\n"
            continue
        if item is None:
            return
        yield _sse(*item)


@router.post("/chat")
async def post_chat(body: ChatIn, request: Request, rt: RT, role: CurrentRole):
    svc = rt.ai
    owner = _owner(request)
    try:
        if not svc.enabled:
            raise AiError(503, "ai_off", "AI is off on this server.")
        if role != "admin" and not rt.settings.ai_chat_viewers:
            raise AiError(403, "chat_not_allowed", "Chat is limited to admins on this server.")
        plan = await asyncio.to_thread(_prepare, rt, body, owner, role)
        # From here to spawn() there is no await: the checks and the claim cannot interleave with another request.
        if owner in svc.in_flight:
            raise AiError(409, "busy", "Your last question is still being answered.")
        wait = svc.limiter.retry_after(owner, rt.settings.ai_chat_per_hour, time.time())
        if wait:
            raise AiError(
                429, "rate_limited", f"Too many questions this hour. Try again in {wait // 60 + 1} minutes.",
                {"Retry-After": str(wait)},
            )
        svc.limiter.record(owner, time.time())
        svc.in_flight.add(owner)
    except AiError as error:
        return _refusal(error)
    svc.spawn(_produce(rt, plan, owner, body.text))
    return StreamingResponse(
        _stream(plan.queue),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- conversations ----------------------------------------------------------------------------------------------


def _not_found() -> JSONResponse:
    return _refusal(AiError(404, "not_found", "No such conversation."))


@router.get("/conversations")
def list_conversations(request: Request, rt: RT) -> list[dict]:
    with open_session(rt.db) as session:
        return conversations.list_for(session, request.session.get("ai_owner"))


@router.get("/conversations/{conversation_id}")
def read_conversation(conversation_id: str, request: Request, rt: RT):
    with open_session(rt.db) as session:
        conversation = conversations.get_owned(session, conversation_id, request.session.get("ai_owner"))
        return conversations.display(session, conversation) if conversation else _not_found()


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, request: Request, rt: RT):
    with open_session(rt.db) as session:
        conversation = conversations.get_owned(session, conversation_id, request.session.get("ai_owner"))
        if conversation is None:
            return _not_found()
        conversations.delete_conversation(session, conversation)
    return Response(status_code=204)


# --- digest -----------------------------------------------------------------------------------------------------


@router.get("/digest")
def get_digest(rt: RT, window: Annotated[int, Query()]):
    """The latest stored digest. Never calls Claude."""
    if window not in Window.__args__:
        return JSONResponse({"detail": "window must be 1 or 3", "code": "bad_window"}, status_code=422)
    found = digests.latest_good(rt.db, window, rt.settings.ai_digest_fresh_min, rt.ai.now())
    if found is None:
        return _refusal(AiError(404, "no_digest", "No digest has been made for this window yet."))
    return found


@router.post("/digest")
async def post_digest(body: DigestIn, rt: RT):
    try:
        return await digests.ensure(rt.ai, body.window, rt.ro_engine)
    except AiError as error:
        return _refusal(error)
