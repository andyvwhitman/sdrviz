"""The streaming tool loop for one question (lane A). Frozen interface: sprint-7.md, Interface 5."""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ..config import Settings
from ..queries.registry import ToolOutcome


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


async def run_turn(
    client, settings: Settings, history: list[dict], user_text: str, now: datetime, execute_tool: ExecuteTool
) -> AsyncIterator[ChatEvent]:
    """history: the conversation's stored messages, oldest first, verbatim. new_messages starts with the user turn
    and the time system message, then every assistant and tool_result message of this turn."""
    raise NotImplementedError("lane A")
    yield  # makes this an async generator
