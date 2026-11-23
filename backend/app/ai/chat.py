"""The streaming tool loop for one question (lane A). Frozen interface: sprint-7.md, Interface 5.

A manual loop over `client.beta.messages.stream(...)` (the beta namespace is where `fallbacks` and `betas` are typed
parameters in anthropic 2.12.0). The loop never touches the database: tools run through the `execute_tool` it is given.
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from ..config import Settings
from ..queries.registry import TOOLS, ToolOutcome
from ..timeutil import TZ
from .client import classify_error
from .pricing import FALLBACK_MODELS, Usage
from .prompts import SYSTEM_PROMPT
from .tools import anthropic_tools

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatEvent:
    kind: Literal["status", "text", "citations", "done", "error"]
    data: dict


# status    {"tool": "search_transcripts", "label": "SEARCHING TRANSCRIPTS"}
# text      {"delta": "..."}
# citations {"items": [{"id": 41207, "time": "...", "freq": "...", "label": "...", "verified": true}]}
# done      {"stop_reason": "end_turn" | "max_steps" | "max_cost", "new_messages": [{role, content}, ...],
#            "usage": Usage, "citations": [...same items...]}
# error     {"code": "refused" | "upstream_error" | "upstream_busy" | "bad_api_key" | "truncated", "message": "..."}
# A turn ends with exactly one done or one error. After an error nothing is stored.

ExecuteTool = Callable[[str, dict], Awaitable[ToolOutcome]]

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000  # adaptive thinking counts toward it
CITATION = re.compile(r"\[rec:(\d+)(?:@[\d:]+)?\]")
# Thinking and tool_use blocks before the last fallback block are not echoed back (model-migration.md, echoing
# fallback turns); the fallback block itself stays where it was.
_DROPPED_BEFORE_FALLBACK = {"thinking", "redacted_thinking", "tool_use"}


def _error(code: str, message: str, usage: Usage | None = None) -> ChatEvent:
    """`usage` is what Anthropic billed so far this turn; the route records it (decision 104) and does not send it."""
    data: dict = {"code": code, "message": message}
    if usage is not None:
        data["usage"] = usage
    return ChatEvent("error", data)


def _block_dict(block) -> dict:
    """A content block as the JSON the API sent, for verbatim storage and replay."""
    return block if isinstance(block, dict) else block.to_dict()


def replay_content(blocks: list) -> list[dict]:
    """The assistant content to store: every block as received, minus what a mid-output fallback says to omit."""
    content = [_block_dict(block) for block in blocks]
    last_fallback = max((i for i, block in enumerate(content) if block["type"] == "fallback"), default=-1)
    return [
        block
        for i, block in enumerate(content)
        if not (i < last_fallback and block["type"] in _DROPPED_BEFORE_FALLBACK)
    ]


def usage_of(message, model: str) -> Usage:
    """Tokens of one response. Fallback attempts bill at their own rates; pricing at `model` errs high (Opus)."""
    usage = message.usage
    return Usage(
        model,
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", None) or 0,
    )


def time_message(now: datetime) -> dict:
    """The current time as a mid-conversation system message (no beta header; the system prompt stays frozen)."""
    local = (now if now.tzinfo else now.replace(tzinfo=UTC)).astimezone(TZ)
    return {"role": "system", "content": f"Current local time: {local:%A %Y-%m-%d %H:%M %Z} (America/New_York)."}


def _citable_from_history(history: list[dict]) -> dict[int, dict]:
    """Rows of earlier tool results in this conversation, so a follow-up may cite them again."""
    found: dict[int, dict] = {}
    for message in history:
        content = message.get("content")
        if message.get("role") != "user" or not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_result" or block.get("is_error"):
                continue
            try:
                rows = json.loads(block["content"]).get("rows", [])
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict) and isinstance(row.get("id"), int):
                    found[row["id"]] = {"time": row.get("time"), "freq": row.get("freq"), "label": row.get("label")}
    return found


def check_citations(text: str, citable: dict[int, dict]) -> list[dict]:
    """Every distinct [rec:ID] in `text`, in order of first use; verified when a tool returned that id."""
    items = []
    for match in CITATION.finditer(text):
        rec_id = int(match.group(1))
        if any(item["id"] == rec_id for item in items):
            continue
        known = citable.get(rec_id)
        if known is None:
            log.warning("model cited recording %s that no tool returned", rec_id)
        items.append(
            {
                "id": rec_id,
                "time": known["time"] if known else None,
                "freq": known["freq"] if known else None,
                "label": known["label"] if known else None,
                "verified": known is not None,
            }
        )
    return items


async def _run_tool(block, execute_tool: ExecuteTool, citable: dict[int, dict]) -> dict:
    """One tool_result block. A bad input or a crashing tool becomes is_error text, never an exception."""
    if not isinstance(block.input, dict):
        outcome = ToolOutcome(
            "The tool input was not a JSON object. Call the tool again with valid arguments.", True, {}
        )
    else:
        try:
            outcome = await execute_tool(block.name, block.input)
        except Exception:
            log.exception("tool %s raised", block.name)
            outcome = ToolOutcome(f"internal error in {block.name}", True, {})
    citable.update(outcome.citable)
    result = {"type": "tool_result", "tool_use_id": block.id, "content": outcome.text}
    if outcome.is_error:
        result["is_error"] = True
    return result


def _skipped_results(tool_uses: list, reason: str) -> list[dict]:
    """Answer tool calls we will not run, so the stored history stays valid to replay."""
    return [{"type": "tool_result", "tool_use_id": b.id, "content": reason, "is_error": True} for b in tool_uses]


async def run_turn(
    client,
    settings: Settings,
    history: list[dict],
    user_text: str,
    now: datetime,
    execute_tool: ExecuteTool,
    on_usage: Callable[[Usage], None] | None = None,
) -> AsyncIterator[ChatEvent]:
    """history: the conversation's stored messages, oldest first, verbatim. new_messages starts with the user turn
    and the time system message, then every assistant and tool_result message of this turn.
    on_usage gets the running total after each billed step, so a caller that is cancelled mid-turn still knows it."""
    new_messages: list[dict] = [{"role": "user", "content": user_text}, time_message(now)]
    citable = _citable_from_history(history)
    usage = Usage(settings.ai_model)
    tools = anthropic_tools()
    system = [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
    fallback = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if settings.ai_model in FALLBACK_MODELS else {}
    stop_reason = "end_turn"

    for step in range(1, settings.ai_max_tool_steps + 1):
        # No thinking, tool_choice, temperature or prefill: adaptive thinking is the default and forced tools 400.
        request = dict(
            model=settings.ai_model,
            max_tokens=MAX_TOKENS,
            output_config={"effort": settings.ai_chat_effort},
            system=system,
            tools=tools,
            messages=[*history, *new_messages],
            cache_control={"type": "ephemeral"},
            **fallback,
        )
        try:
            async with client.beta.messages.stream(**request) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield ChatEvent("text", {"delta": event.text})
                    elif event.type == "content_block_start" and event.content_block.type == "tool_use":
                        name = event.content_block.name
                        label = TOOLS[name].label if name in TOOLS else name.upper().replace("_", " ")
                        yield ChatEvent("status", {"tool": name, "label": label})
                message = await stream.get_final_message()
        except Exception as exc:  # the typed chain is mapped in client.classify_error
            log.warning("Claude call failed: %s: %s", type(exc).__name__, exc)
            yield _error(*classify_error(exc), usage if usage.cost_usd else None)
            return

        step_usage = usage_of(message, settings.ai_model)
        usage = usage + step_usage
        if on_usage:
            on_usage(usage)
        log.info(
            "ai step %d: in=%d out=%d cache_read=%d cache_write=%d stop=%s",
            step,
            step_usage.input_tokens,
            step_usage.output_tokens,
            step_usage.cache_read_tokens,
            step_usage.cache_write_tokens,
            message.stop_reason,
        )

        # Gates before anything is stored or run: a refused turn and a truncated tool input never execute tools.
        if message.stop_reason == "refusal":
            yield _error("refused", "Claude declined to answer this question.", usage)
            return
        if message.stop_reason == "max_tokens":
            yield _error("truncated", "The answer was cut off before it finished. Ask a narrower question.", usage)
            return
        content = replay_content(message.content)
        if not content:
            yield _error("upstream_error", "Claude returned an empty answer. Try again.", usage)
            return
        new_messages.append({"role": "assistant", "content": content})

        tool_uses = [block for block in message.content if block.type == "tool_use"]
        if not tool_uses:
            break

        over_cost = usage.cost_usd >= settings.ai_question_max_usd
        if over_cost or step == settings.ai_max_tool_steps:
            stop_reason = "max_cost" if over_cost else "max_steps"
            reason = f"Not run: the {'cost' if over_cost else 'tool step'} limit for this question was reached."
            new_messages.append({"role": "user", "content": _skipped_results(tool_uses, reason)})
            break

        # All results of one step go back in one user message, in call order.
        results = await asyncio.gather(*(_run_tool(block, execute_tool, citable) for block in tool_uses))
        new_messages.append({"role": "user", "content": list(results)})

    turn_text = "".join(
        block["text"]
        for m in new_messages
        if m["role"] == "assistant"
        for block in m["content"]
        if block["type"] == "text"
    )
    citations = check_citations(turn_text, citable)
    if citations:
        yield ChatEvent("citations", {"items": citations})
    yield ChatEvent(
        "done", {"stop_reason": stop_reason, "new_messages": new_messages, "usage": usage, "citations": citations}
    )
