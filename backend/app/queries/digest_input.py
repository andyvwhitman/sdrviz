"""The input of one digest: a window of usable transcripts grouped by frequency (lane Q)."""

import hashlib
import json
from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..models import Frequency
from ..recordings.models import Recording
from ..timeutil import TZ, local_iso
from .common import LIST_TEXT_CHARS
from .quality import is_noise, normalise

CAP_1H_CHARS = 40_000  # characters of row text
CAP_3H_CHARS = 100_000
REPEAT_GAP = timedelta(minutes=10)  # the same words on one frequency this soon after the last time are one row


def _cap(window_hours: int) -> int:
    return CAP_1H_CHARS if window_hours <= 1 else CAP_3H_CHARS


def _collapse(rows: list[Recording]) -> list[dict]:
    """Chronological rows of one frequency; repeats of the same words within REPEAT_GAP fold into the first (`x`)."""
    kept: list[dict] = []
    last_seen: dict[str, tuple[dict, datetime]] = {}  # normalised text -> (its kept row, when it was last heard)
    for r in rows:
        key = normalise(r.transcript)
        earlier = last_seen.get(key)
        if earlier and r.started_at - earlier[1] <= REPEAT_GAP:
            earlier[0]["x"] = earlier[0].get("x", 1) + 1
            last_seen[key] = (earlier[0], r.started_at)
            continue
        row = {"id": r.id, "t": r.started_at.astimezone(TZ).strftime("%H:%M"), "text": r.transcript[:LIST_TEXT_CHARS]}
        kept.append(row)
        last_seen[key] = (row, r.started_at)
    return kept


def build_digest_input(session: Session, window_hours: int, until: datetime) -> dict:
    since = until - timedelta(hours=window_hours)
    recordings = session.exec(
        select(Recording)
        .where(Recording.started_at >= since, Recording.started_at < until)
        .order_by(Recording.started_at, Recording.id)
    ).all()
    frequencies = {f.id: f for f in session.exec(select(Frequency))}

    per_frequency: dict[str, dict] = {}
    usable: dict[str, list[Recording]] = {}
    pending = noise = with_text = 0
    for r in recordings:
        entry = per_frequency.setdefault(r.frequency_id, {"tx": 0, "airtime_s": 0.0})
        entry["tx"] += 1
        entry["airtime_s"] += r.duration_s
        if r.transcript_state == "pending":
            pending += 1
        elif r.transcript_state != "done":
            continue
        elif is_noise(r.transcript, r.duration_s):
            noise += 1
        else:
            with_text += 1
            usable.setdefault(r.frequency_id, []).append(r)

    order = sorted(per_frequency, key=lambda f: (-per_frequency[f]["tx"], f))  # busiest first
    groups = []
    for frequency_id in order:
        if frequency_id not in usable:
            continue
        frequency = frequencies.get(frequency_id)
        groups.append(
            {
                "freq": frequency_id,
                "label": frequency.label if frequency else frequency_id,
                "use": frequency.use if frequency else "",
                "rows": _collapse(usable[frequency_id]),
            }
        )

    omitted = _drop_oldest(groups, {r.id: r.started_at for r in recordings}, _cap(window_hours))
    groups = [g for g in groups if g["rows"]]
    by_id = {r.id: r for r in recordings}
    cited = [
        {
            "id": row["id"],
            "time": local_iso(by_id[row["id"]].started_at),
            "freq": g["freq"],
            "label": g["label"],
        }
        for g in groups
        for row in g["rows"]
    ]
    canonical = json.dumps(groups, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {
        "window": {"hours": window_hours, "since": local_iso(since), "until": local_iso(until)},
        "stats": {
            "transmissions": len(recordings),
            "with_text": with_text,
            "noise": noise,
            "used": sum(len(g["rows"]) for g in groups),
            "omitted": omitted,
            "pending": pending,
            "by_frequency": [
                {
                    "freq": f,
                    "label": frequencies[f].label if f in frequencies else f,
                    "tx": per_frequency[f]["tx"],
                    "airtime_s": round(per_frequency[f]["airtime_s"], 1),
                }
                for f in order
            ],
        },
        "groups": groups,
        "recordings": cited,  # not part of input_hash: it is derived from the rows in groups
        "input_hash": hashlib.sha256(canonical.encode()).hexdigest(),
    }


def _drop_oldest(groups: list[dict], when: dict[int, datetime], cap_chars: int) -> int:
    """Remove the oldest rows (across all groups) until the row text fits; returns how many were removed."""
    everyone = sorted(((when[row["id"]], row, g) for g in groups for row in g["rows"]), key=lambda item: item[0])
    total = sum(len(row["text"]) for _, row, _ in everyone)
    omitted = 0
    for _, row, group in everyone:
        if total <= cap_chars:
            break
        group["rows"].remove(row)
        total -= len(row["text"])
        omitted += 1
    return omitted
