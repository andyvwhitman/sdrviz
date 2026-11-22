"""Questions about recordings: what was said, how much traffic, which channels (lane Q).

Every function takes typed values (aware UTC datetimes, lists, ints) and returns a JSON-ready dict, shaped as in
sprint-7.md, Interface 2. The `registry.py` adapters parse and clamp before calling.
"""

from datetime import datetime

from sqlmodel import Session


def list_frequencies(session: Session) -> dict:
    raise NotImplementedError("lane Q")


def search_transcripts(
    session: Session,
    query: str,
    since: datetime | None,
    until: datetime,
    frequency_ids: list[str] | None,
    order: str,
    limit: int,
) -> dict:
    raise NotImplementedError("lane Q")


def list_transmissions(
    session: Session,
    since: datetime,
    until: datetime,
    frequency_ids: list[str] | None,
    order: str,
    include_noise: bool,
    limit: int,
) -> dict:
    raise NotImplementedError("lane Q")


def get_recordings(session: Session, recording_ids: list[int]) -> dict:
    raise NotImplementedError("lane Q")


def get_conversation(session: Session, recording_id: int, window_s: int) -> dict:
    raise NotImplementedError("lane Q")


def activity_stats(session: Session, since: datetime, until: datetime, group_by: str) -> dict:
    raise NotImplementedError("lane Q")
