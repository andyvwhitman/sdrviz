"""Questions about recordings: what was said, how much traffic, which channels (lane Q).

Every function takes typed values (aware UTC datetimes, lists, ints) and returns a JSON-ready dict, shaped as in
sprint-7.md, Interface 2. The `registry.py` adapters parse and clamp before calling.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import bindparam, case, func, text
from sqlmodel import Session, col, select

from ..models import Frequency
from ..recordings.models import Recording
from ..timeutil import TZ, local_iso
from .common import (
    FULL_TEXT_CHARS,
    NOTE,
    Lookup,
    assigned_nodes,
    db_text,
    fail,
    recording_row,
    window,
)
from .fts import fts_query
from .quality import is_noise

SEARCH_FETCH = 500  # most FTS hits read before the noise filter
MIN_AND_HITS = 3  # fewer clean hits than this and a multi-word search retries with OR


def _filters(since: datetime | None, until: datetime, frequency_ids: list[str] | None) -> list:
    """The WHERE conditions of a window (since inclusive, until exclusive) on the recording table."""
    conditions = [Recording.started_at < until]
    if since is not None:
        conditions.append(Recording.started_at >= since)
    if frequency_ids:
        conditions.append(col(Recording.frequency_id).in_(frequency_ids))
    return conditions


def _pending(session: Session, conditions: list) -> int:
    stmt = select(func.count()).select_from(Recording).where(*conditions, Recording.transcript_state == "pending")
    return session.exec(stmt).one()


def _envelope(
    rows: list[dict], omitted: int, since: datetime | None, until: datetime, pending: int, noise_dropped: int
) -> dict:
    return {
        "count": len(rows),
        "truncated": omitted > 0,
        "omitted": omitted,
        "window": window(since, until),
        "pending": pending,
        "noise_dropped": noise_dropped,
        "note": NOTE,
        "rows": rows,
    }


def list_frequencies(session: Session) -> dict:
    nodes = assigned_nodes(session)
    rows = [
        {
            "id": f.id,
            "label": f.label,
            "mhz": f.freq_mhz,
            "aar": f.aar_channel,
            "railroad": f.railroad,
            "use": f.use,
            "line": f.line,
            "nodes": nodes.get(f.id, []),
            "enabled": f.id in nodes,
        }
        for f in session.exec(select(Frequency).order_by(Frequency.freq_mhz, Frequency.id))
    ]
    return {"rows": rows}


# --- search ------------------------------------------------------------------------------------------------------


def _match_ids(
    session: Session, match: str, since: datetime | None, until: datetime, frequency_ids: list[str] | None, order: str
) -> list[int]:
    """Recording ids that match, best first (bm25), or by time."""
    sql = [
        "SELECT r.id FROM recording_fts JOIN recording r ON r.id = recording_fts.rowid",
        "WHERE recording_fts MATCH :match AND r.started_at < :until",
    ]
    params: dict = {"match": match, "until": db_text(until), "n": SEARCH_FETCH}
    if since is not None:
        sql.append("AND r.started_at >= :since")
        params["since"] = db_text(since)
    if frequency_ids:
        sql.append("AND r.frequency_id IN :frequencies")
        params["frequencies"] = frequency_ids
    sql.append(
        {
            "relevance": "ORDER BY bm25(recording_fts), r.started_at DESC",
            "newest": "ORDER BY r.started_at DESC, r.id DESC",
            "oldest": "ORDER BY r.started_at, r.id",
        }[order]
    )
    sql.append("LIMIT :n")
    statement = text(" ".join(sql))
    if frequency_ids:
        statement = statement.bindparams(bindparam("frequencies", expanding=True))
    return list(session.connection().execute(statement, params).scalars())


def _load(session: Session, ids: list[int]) -> list[Recording]:
    """Recordings by id, in the order of `ids`."""
    if not ids:
        return []
    found = {r.id: r for r in session.exec(select(Recording).where(col(Recording.id).in_(ids)))}
    return [found[i] for i in ids if i in found]


def search_transcripts(
    session: Session,
    query: str,
    since: datetime | None,
    until: datetime,
    frequency_ids: list[str] | None,
    order: str,
    limit: int,
) -> dict:
    if order not in ("relevance", "newest", "oldest"):
        fail("order must be one of relevance, newest, oldest")
    try:
        match_all = fts_query(query)
        match_any = fts_query(query, any_term=True)
    except ValueError as error:
        fail(str(error))

    def search(expression: str) -> tuple[list[Recording], int]:
        found = _load(session, _match_ids(session, expression, since, until, frequency_ids, order))
        clean = [r for r in found if not is_noise(r.transcript, r.duration_s)]
        return clean, len(found) - len(clean)

    clean, dropped = search(match_all)
    mode = "all"
    if len(clean) < MIN_AND_HITS and match_any != match_all:
        wider, wider_dropped = search(match_any)
        if len(wider) > len(clean):
            clean, dropped, mode = wider, wider_dropped, "any"
    lookup = Lookup(session)
    rows = [recording_row(r, lookup) for r in clean[:limit]]
    pending = _pending(session, _filters(since, until, frequency_ids))
    result = _envelope(rows, max(0, len(clean) - limit), since, until, pending, dropped)
    return {**result, "match": mode}


# --- windows -----------------------------------------------------------------------------------------------------


def list_transmissions(
    session: Session,
    since: datetime,
    until: datetime,
    frequency_ids: list[str] | None,
    order: str,
    include_noise: bool,
    limit: int,
) -> dict:
    if order not in ("oldest", "newest"):
        fail("order must be oldest or newest")
    conditions = _filters(since, until, frequency_ids)
    by_time = (
        (Recording.started_at, Recording.id)
        if order == "oldest"
        else (col(Recording.started_at).desc(), col(Recording.id).desc())
    )
    stmt = select(Recording).where(*conditions, Recording.transcript_state == "done").order_by(*by_time)
    lookup = Lookup(session)
    rows: list[dict] = []
    omitted = dropped = 0
    for recording in session.exec(stmt):
        if not include_noise and is_noise(recording.transcript, recording.duration_s):
            dropped += 1
        elif len(rows) < limit:
            rows.append(recording_row(recording, lookup))
        else:
            omitted += 1
    return _envelope(rows, omitted, since, until, _pending(session, conditions), dropped)


def get_recordings(session: Session, recording_ids: list[int]) -> dict:
    lookup = Lookup(session)
    found = _load(session, list(dict.fromkeys(recording_ids)))
    rows = []
    for recording in found:
        frequency = lookup.frequencies.get(recording.frequency_id)
        rows.append(
            {
                **recording_row(recording, lookup, FULL_TEXT_CHARS),
                "mhz": frequency.freq_mhz if frequency else None,
                "aar": recording.aar_channel,
                "audio": recording.audio_state == "ok",
                "state": recording.transcript_state,
            }
        )
    result = {"count": len(rows), "truncated": False, "omitted": 0, "note": NOTE, "rows": rows}
    if missing := [i for i in dict.fromkeys(recording_ids) if i not in {r.id for r in found}]:
        result["missing"] = missing
    return result


def get_conversation(session: Session, recording_id: int, window_s: int) -> dict:
    anchor = session.get(Recording, recording_id)
    if anchor is None:
        fail(f"no recording {recording_id}: use an id from search_transcripts or list_transmissions")
    since = anchor.started_at - timedelta(seconds=window_s)
    until = anchor.started_at + timedelta(seconds=window_s)
    conditions = [
        Recording.frequency_id == anchor.frequency_id,
        Recording.started_at >= since,
        Recording.started_at <= until,
    ]
    stmt = select(Recording).where(*conditions, Recording.transcript_state == "done")
    lookup = Lookup(session)
    rows: list[dict] = []
    dropped = 0
    for recording in session.exec(stmt.order_by(Recording.started_at, Recording.id)):
        if recording.id != anchor.id and is_noise(recording.transcript, recording.duration_s):
            dropped += 1
        else:
            rows.append(recording_row(recording, lookup))
    pending = session.exec(
        select(func.count()).select_from(Recording).where(*conditions, Recording.transcript_state == "pending")
    ).one()
    return {**_envelope(rows, 0, since, until, pending, dropped), "anchor": anchor.id}


# --- statistics --------------------------------------------------------------------------------------------------


def _aware(value) -> datetime:
    """A min/max of started_at: aware UTC, whatever the driver handed back."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def activity_stats(session: Session, since: datetime, until: datetime, group_by: str) -> dict:
    keys = {
        "frequency": Recording.frequency_id,
        "node": func.coalesce(Recording.node_id, Recording.feed_id),
        "hour": func.strftime("%Y-%m-%d %H", Recording.started_at),  # UTC hours start on local hours
    }
    if group_by not in keys:
        fail("group_by must be one of frequency, hour, node")
    key = keys[group_by].label("k")
    in_window = _filters(since, until, None)

    def count(state: str, *more: str):
        return func.sum(case((col(Recording.transcript_state).in_((state, *more)), 1), else_=0))

    totals = session.exec(
        select(
            key,
            func.count(),
            func.sum(Recording.duration_s),
            count("done"),
            count("empty", "failed"),
            count("pending"),
            func.min(Recording.started_at),
            func.max(Recording.started_at),
        )
        .where(*in_window)
        .group_by(key)
    ).all()
    # Noise is judged per distinct text: a handful of phantoms account for most of it.
    texts = session.exec(
        select(key, Recording.transcript, func.count())
        .where(*in_window, Recording.transcript_state == "done")
        .group_by(key, Recording.transcript)
    ).all()
    noise: dict[str, int] = {}
    for k, transcript, n in texts:
        if is_noise(transcript):
            noise[k] = noise.get(k, 0) + n

    lookup = Lookup(session)
    groups = []
    sums = dict.fromkeys(("tx", "airtime_s", "with_text", "noise", "empty", "pending"), 0)
    for k, tx, airtime, done, empty, pending, first, last in totals:
        if group_by == "hour":
            hour = datetime.strptime(k, "%Y-%m-%d %H").replace(tzinfo=UTC).astimezone(TZ)
            name = label = hour.isoformat(timespec="minutes")
        elif group_by == "node":
            name = label = lookup.node_key(k)
        else:
            name, label = k, lookup.label(k)
        with_text = done - noise.get(k, 0)
        for field, value in zip(sums, (tx, airtime or 0, with_text, noise.get(k, 0), empty, pending), strict=True):
            sums[field] += value
        groups.append(
            {
                "key": name,
                "label": label,
                "tx": tx,
                "airtime_s": round(airtime or 0, 1),
                "with_text": with_text,
                "first": local_iso(_aware(first)),
                "last": local_iso(_aware(last)),
            }
        )
    groups.sort(key=lambda g: g["key"] if group_by == "hour" else (-g["tx"], g["key"]))
    sums["airtime_s"] = round(sums["airtime_s"], 1)
    return {"window": window(since, until), "group_by": group_by, "totals": sums, "groups": groups}
