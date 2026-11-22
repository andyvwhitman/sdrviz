"""One structured call that summarises a window of transcripts (lane A). Frozen interface: sprint-7.md, Interface 5."""

from dataclasses import dataclass

from ..config import Settings
from .pricing import Usage

DIGEST_SCHEMA: dict = {}  # lane A: the structured-output JSON Schema of DigestResult.body


@dataclass(frozen=True)
class DigestResult:
    body: dict  # {"headline": str, "topics": [{"title", "summary", "frequency_ids", "first_at", "last_at",
    #   "recording_ids", "confidence"}], "quality_note": str}; ids not in the input already dropped
    usage: Usage
    model: str


class DigestFailed(Exception):
    """Refusal, max_tokens, invalid JSON or an upstream error; the message says which."""


async def generate_digest(client, settings: Settings, digest_input: dict) -> DigestResult:
    raise NotImplementedError("lane A")
