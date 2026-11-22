"""The input of one digest: a window of usable transcripts grouped by frequency (lane Q)."""

from datetime import datetime

from sqlmodel import Session


def build_digest_input(session: Session, window_hours: int, until: datetime) -> dict:
    raise NotImplementedError("lane Q")
