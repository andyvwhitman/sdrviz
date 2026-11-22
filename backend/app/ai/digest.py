"""One structured call that summarises a window of transcripts (lane A). Frozen interface: sprint-7.md, Interface 5."""

import json
import logging
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from ..config import Settings
from .chat import FALLBACK_BETA, MAX_TOKENS, usage_of
from .client import classify_error
from .pricing import FALLBACK_MODELS, Usage
from .prompts import DIGEST_PROMPT

log = logging.getLogger(__name__)

QUIET_BELOW = 3  # fewer usable transmissions than this: no call (decision 87)


def _object(**properties: dict) -> dict:
    """A strict-output object: every property required, nothing else allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_TEXT = {"type": "string"}
# The structured-output JSON Schema of DigestResult.body (no minimum/maximum/format: not supported in strict mode).
DIGEST_SCHEMA: dict = _object(
    headline=_TEXT,
    topics={
        "type": "array",
        "items": _object(
            title=_TEXT,
            summary=_TEXT,
            frequency_ids={"type": "array", "items": _TEXT},
            first_at=_TEXT,
            last_at=_TEXT,
            recording_ids={"type": "array", "items": {"type": "integer"}},
            confidence={"type": "string", "enum": ["low", "medium", "high"]},
        ),
    },
    quality_note=_TEXT,
)


class _Topic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    summary: str
    frequency_ids: list[str]
    first_at: str
    last_at: str
    recording_ids: list[int]
    confidence: Literal["low", "medium", "high"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    topics: list[_Topic]
    quality_note: str


@dataclass(frozen=True)
class DigestResult:
    body: dict  # {"headline": str, "topics": [{"title", "summary", "frequency_ids", "first_at", "last_at",
    #   "recording_ids", "confidence"}], "quality_note": str}; ids not in the input already dropped
    usage: Usage
    model: str


class DigestFailed(Exception):
    """Refusal, max_tokens, invalid JSON or an upstream error; the message says which."""


def _input_ids(digest_input: dict) -> tuple[set[int], set[str]]:
    groups = digest_input.get("groups", [])
    recording_ids = {row["id"] for group in groups for row in group["rows"]}
    return recording_ids, {group["freq"] for group in groups}


def _parse(message, digest_input: dict) -> dict:
    """The validated body with ids and frequencies that were not in the input dropped."""
    if message.stop_reason == "refusal":
        raise DigestFailed("Claude declined to summarise this window (refusal)")
    if message.stop_reason == "max_tokens":
        raise DigestFailed("the digest was cut off (max_tokens)")
    text = next((block.text for block in message.content if block.type == "text"), None)
    if text is None:
        raise DigestFailed("Claude returned no text")
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise DigestFailed("invalid JSON from Claude") from exc
    try:
        body = _Body.model_validate(data)
    except ValidationError as exc:
        raise DigestFailed(f"the digest did not match the schema ({exc.error_count()} errors)") from exc

    known_ids, known_freqs = _input_ids(digest_input)
    by_id = {r["id"]: r for r in digest_input.get("recordings", [])}
    topics = []
    for topic in body.topics:
        item = topic.model_dump()
        item["recording_ids"] = [i for i in item["recording_ids"] if i in known_ids]
        item["frequency_ids"] = [f for f in item["frequency_ids"] if f in known_freqs]
        item["recordings"] = [by_id[i] for i in item["recording_ids"] if i in by_id]  # decision 99
        topics.append(item)
    return {"headline": body.headline, "topics": topics, "quality_note": body.quality_note}


async def generate_digest(client, settings: Settings, digest_input: dict) -> DigestResult:
    model = settings.ai_digest_model
    used = digest_input.get("stats", {}).get("used", 0)
    if used < QUIET_BELOW:  # the caller normally stores `quiet` itself; this keeps a stray call free
        body = {"headline": f"Quiet: {used} usable transmissions", "topics": [], "quality_note": ""}
        return DigestResult(body, Usage(model), model)

    # The model sees window, stats and groups only; `recordings` is joined back in after the call.
    prompt_input = {key: digest_input[key] for key in ("window", "stats", "groups") if key in digest_input}
    fallback = {"betas": [FALLBACK_BETA], "fallbacks": "default"} if model in FALLBACK_MODELS else {}
    try:
        message = await client.beta.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            output_config={
                "effort": settings.ai_digest_effort,
                "format": {"type": "json_schema", "schema": DIGEST_SCHEMA},
            },
            system=[{"type": "text", "text": DIGEST_PROMPT, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": json.dumps(prompt_input, ensure_ascii=False, separators=(",", ":"))}],
            **fallback,
        )
    except Exception as exc:
        log.warning("digest call failed: %s: %s", type(exc).__name__, exc)
        code, sentence = classify_error(exc)
        raise DigestFailed(f"{code}: {sentence}") from exc

    return DigestResult(_parse(message, digest_input), usage_of(message, model), model)
