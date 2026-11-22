"""Full-text search over recording transcripts (lane Q).

`recording_fts` is an FTS5 external-content table over `recording.transcript`. Triggers keep it in step and index
only rows whose `transcript_state` is `done`. Kept free of app imports: `db.py` calls `ensure_recording_fts`.
"""

import logging
import re

from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

TABLE = """
CREATE VIRTUAL TABLE recording_fts USING fts5(
  transcript, content='recording', content_rowid='id', tokenize="porter unicode61 remove_diacritics 2"
)
"""
TRIGGERS = [
    """
    CREATE TRIGGER IF NOT EXISTS recording_fts_ai AFTER INSERT ON recording WHEN new.transcript_state = 'done' BEGIN
      INSERT INTO recording_fts(rowid, transcript) VALUES (new.id, new.transcript);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS recording_fts_au AFTER UPDATE OF transcript, transcript_state ON recording BEGIN
      INSERT INTO recording_fts(recording_fts, rowid, transcript)
        SELECT 'delete', old.id, old.transcript WHERE old.transcript_state = 'done';
      INSERT INTO recording_fts(rowid, transcript)
        SELECT new.id, new.transcript WHERE new.transcript_state = 'done';
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS recording_fts_ad AFTER DELETE ON recording BEGIN
      INSERT INTO recording_fts(recording_fts, rowid, transcript)
        SELECT 'delete', old.id, old.transcript WHERE old.transcript_state = 'done';
    END
    """,
]
INDEX = "CREATE INDEX IF NOT EXISTS ix_recording_freq_started ON recording (frequency_id, started_at)"
BACKFILL = """
INSERT INTO recording_fts(rowid, transcript) SELECT id, transcript FROM recording WHERE transcript_state = 'done'
"""

STOP_WORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "is", "was", "it", "for", "by", "with", "that",
    "this", "be", "are", "were", "what", "who", "when", "where", "did", "do", "does", "about", "any", "there",
}  # fmt: skip
_TOKEN = re.compile(r"[A-Za-z0-9]+")
_SPOKEN_DIGITS = (2, 4)  # "231" is also said and transcribed as "2 3 1"


def ensure_recording_fts(engine: Engine) -> None:
    """Create recording_fts, its triggers and the freq/started index, and backfill once; idempotent."""
    with engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM sqlite_master WHERE name = 'recording_fts'")).first()
        if not exists:
            conn.execute(text(TABLE))
            conn.execute(text(BACKFILL))
            count = conn.execute(text("SELECT COUNT(*) FROM recording WHERE transcript_state = 'done'")).scalar()
            log.info("recording_fts created and backfilled with %d transcripts", count)
        for statement in TRIGGERS:
            conn.execute(text(statement))
        conn.execute(text(INDEX))


def _merge_digit_runs(tokens: list[str]) -> list[str]:
    """Single spoken digits next to each other ("2 3 1") become one number ("231") so both spellings match."""
    merged: list[str] = []
    run: list[str] = []

    def flush() -> None:
        if _SPOKEN_DIGITS[0] <= len(run) <= _SPOKEN_DIGITS[1]:
            merged.append("".join(run))
        else:
            merged.extend(run)
        run.clear()

    for token in tokens:
        if len(token) == 1 and token.isdigit():
            run.append(token)
        else:
            flush()
            merged.append(token)
    flush()
    return merged


def _term(token: str) -> str:
    """One quoted token; a number of 2-4 digits also matches its spaced form."""
    if token.isdigit() and _SPOKEN_DIGITS[0] <= len(token) <= _SPOKEN_DIGITS[1]:
        return f'("{token}" OR "{" ".join(token)}")'
    return f'"{token}"'


def fts_query(text: str, *, any_term: bool = False) -> str:
    """A safe MATCH expression from free text; ValueError if nothing is left. Only `[A-Za-z0-9]+` tokens survive and
    each is quoted, so nothing the model wrote can be read as FTS syntax."""
    tokens = [t.lower() for t in _TOKEN.findall(text)]
    tokens = _merge_digit_runs([t for t in tokens if t not in STOP_WORDS])
    if not tokens:
        raise ValueError("the query has no searchable words: use words or numbers")
    return (" OR " if any_term else " AND ").join(_term(t) for t in tokens)
