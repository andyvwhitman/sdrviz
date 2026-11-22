"""Full-text search over recording transcripts (lane Q)."""

from sqlalchemy.engine import Engine


def ensure_recording_fts(engine: Engine) -> None:
    """Create recording_fts, its triggers and the freq/started index, and backfill once; idempotent. Lane Q."""


def fts_query(text: str, *, any_term: bool = False) -> str:
    """A safe MATCH expression from free text; ValueError if nothing is left. Lane Q."""
    raise NotImplementedError("lane Q")
