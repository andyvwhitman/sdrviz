"""Caps, result fitting and frequency lookup shared by the query functions (lane Q)."""

from sqlmodel import Session

MAX_RESULT_CHARS = 24_000


def fit(result: dict, max_chars: int = MAX_RESULT_CHARS) -> dict:
    """Drop rows from the end until the compact JSON is at most `max_chars`, and set `truncated`, `omitted` and
    `"hint": "narrow the time window or add frequency_ids"`. Lane Q implements this; for now it is the identity."""
    return result


def resolve_frequencies(session: Session, values: list[str]) -> list[str]:
    """Frequency ids from ids, labels or MHz strings, case-insensitively. An unknown one raises ToolError listing the
    valid ids. Lane Q."""
    raise NotImplementedError("lane Q")
