"""A scripted stand-in for `anthropic.AsyncAnthropic`: no network, every request recorded.

Responses are real SDK `BetaMessage` objects, so `to_dict()` and the usage fields behave as in production. A script is
a list with one entry per API call, in order; an entry is a message (from `message()`) or an exception to raise.

    fake = FakeClaude([message([tool_use_block("t1", "get_recordings", {"recording_ids": [1]})], "tool_use"),
                       message([text_block("Done [rec:1].")])])
    async with fake.beta.messages.stream(...) as stream: ...
"""

import copy
from types import SimpleNamespace

import anthropic
import httpx2
from anthropic.types.beta import BetaMessage, BetaTextBlock, BetaThinkingBlock, BetaToolUseBlock, BetaUsage


def text_block(text: str) -> BetaTextBlock:
    return BetaTextBlock(type="text", text=text, citations=None)


def thinking_block(signature: str = "sig-1") -> BetaThinkingBlock:
    return BetaThinkingBlock(type="thinking", thinking="", signature=signature)


def tool_use_block(tool_id: str, name: str, tool_input: dict) -> BetaToolUseBlock:
    return BetaToolUseBlock(type="tool_use", id=tool_id, name=name, input=tool_input)


def message(
    content: list,
    stop_reason: str = "end_turn",
    *,
    input_tokens: int = 100,
    output_tokens: int = 50,
    cache_read: int = 0,
    cache_write: int = 0,
    model: str = "claude-opus-5-5",
) -> BetaMessage:
    return BetaMessage(
        id="msg_fake",
        type="message",
        role="assistant",
        model=model,
        content=content,
        stop_reason=stop_reason,
        stop_sequence=None,
        usage=BetaUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_input_tokens=cache_read,
            cache_creation_input_tokens=cache_write,
        ),
    )


def api_error(cls: type[anthropic.APIStatusError], status: int = 500) -> anthropic.APIStatusError:
    """An SDK status error as the SDK itself raises it, built on an httpx2 response."""
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(status, request=request), body=None)


def connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))


def stream_events(msg: BetaMessage) -> list[SimpleNamespace]:
    """The events a real stream would yield for `msg`: block starts, text deltas (two chunks per text block)."""
    events = []
    for block in msg.content:
        events.append(SimpleNamespace(type="content_block_start", content_block=block))
        if block.type == "text":
            half = len(block.text) // 2
            for chunk in (block.text[:half], block.text[half:]):
                if chunk:
                    events.append(SimpleNamespace(type="text", text=chunk))
    return events


class _Stream:
    """What `async with client.beta.messages.stream(...)` gives: an async iterator plus get_final_message()."""

    def __init__(self, msg: BetaMessage):
        self._msg = msg
        self._events = iter(stream_events(msg))

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._events)
        except StopIteration:
            raise StopAsyncIteration from None

    async def get_final_message(self) -> BetaMessage:
        return self._msg


class _StreamManager:
    def __init__(self, item):
        self._item = item

    async def __aenter__(self) -> _Stream:
        if isinstance(self._item, BaseException):
            raise self._item
        return _Stream(self._item)

    async def __aexit__(self, *exc_info) -> None:
        return None


class _Messages:
    def __init__(self, fake: "FakeClaude"):
        self._fake = fake

    def stream(self, **request) -> _StreamManager:
        return _StreamManager(self._fake._next("stream", request))

    async def create(self, **request) -> BetaMessage:
        item = self._fake._next("create", request)
        if isinstance(item, BaseException):
            raise item
        return item


class FakeClaude:
    """`beta.messages.stream` / `beta.messages.create` (and the same on `messages`) replaying `script` in order."""

    def __init__(self, script: list):
        self.script = list(script)
        self.requests: list[dict] = []  # deep copies, so later mutation of the caller's lists cannot rewrite them
        self.calls: list[str] = []
        self.beta = SimpleNamespace(messages=_Messages(self))
        self.messages = self.beta.messages
        self.closed = False

    def _next(self, kind: str, request: dict):
        self.calls.append(kind)
        self.requests.append(copy.deepcopy(request))
        if not self.script:
            raise AssertionError("FakeClaude: more API calls than scripted responses")
        return self.script.pop(0)

    async def close(self) -> None:
        self.closed = True
