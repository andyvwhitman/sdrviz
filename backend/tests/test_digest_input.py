"""build_digest_input: dedupe, noise, grouping, caps and the stable hash."""

from datetime import timedelta

import pytest
from sqlmodel import Session

from app.queries.digest_input import CAP_1H_CHARS, build_digest_input
from tests.query_db import NOW, make_db
from tests.recording_factory import add_recording, seed_recordings


@pytest.fixture
def session(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        yield session
    engine.dispose()


def said(session, minutes_ago, text, freq="amtk-k-tower", **fields):
    return add_recording(
        session, started_at=NOW - timedelta(minutes=minutes_ago), transcript=text, frequency_id=freq, **fields
    )


def test_shape_and_stats(session):
    seed_recordings(session, NOW)
    result = build_digest_input(session, 3, NOW)
    assert set(result) == {"window", "stats", "groups", "recordings", "input_hash"}
    assert result["window"]["hours"] == 3 and result["window"]["until"] == "2026-11-22T14:05:09-05:00"
    assert result["window"]["since"] == "2026-11-22T11:05:09-05:00"
    stats = result["stats"]
    assert stats["pending"] == 1 and stats["noise"] == 1 and stats["omitted"] == 0
    assert stats["used"] == sum(len(g["rows"]) for g in result["groups"]) == stats["with_text"]
    assert {"freq", "label", "tx", "airtime_s"} == set(stats["by_frequency"][0])
    group = result["groups"][0]
    assert set(group) == {"freq", "label", "use", "rows"} and set(group["rows"][0]) <= {"id", "t", "text", "x"}
    assert len(result["input_hash"]) == 64


def test_repeats_collapse_with_x(session):
    first = said(session, 50, "Radio check.")
    said(session, 48, "radio check")
    said(session, 45, "Radio check!")
    said(session, 10, "Radio check.")  # long after the others: its own row
    result = build_digest_input(session, 1, NOW)
    [group] = result["groups"]
    assert [(r["id"], r.get("x")) for r in group["rows"]][0] == (first.id, 3)
    assert "x" not in group["rows"][1]
    assert result["stats"]["with_text"] == 4 and result["stats"]["used"] == 2


def test_noise_is_excluded_and_counted(session):
    said(session, 30, "Thank you.")
    said(session, 29, "Roger.")
    said(session, 28, "", transcript_state="empty")
    result = build_digest_input(session, 1, NOW)
    assert [r["text"] for g in result["groups"] for r in g["rows"]] == ["Roger."]
    assert result["stats"]["noise"] == 1 and result["stats"]["transmissions"] == 3


def test_groups_busiest_first_and_chronological_inside(session):
    said(session, 50, "CSX one.", freq="csx-road")
    for minutes in (40, 20, 30):
        said(session, minutes, f"Tower call {minutes}.")
    result = build_digest_input(session, 1, NOW)
    assert [g["freq"] for g in result["groups"]] == ["amtk-k-tower", "csx-road"]
    assert [r["text"] for r in result["groups"][0]["rows"]] == ["Tower call 40.", "Tower call 30.", "Tower call 20."]
    assert result["groups"][0]["label"] == "K TOWER" and result["groups"][0]["use"] == "terminal"
    assert result["groups"][0]["rows"][0]["t"] == "13:25"  # local time


def test_one_hour_cap_drops_the_oldest_rows(session):
    ids = []
    for i in range(160):  # 160 rows x 280 characters (the row cap) is over the 40,000 character cap
        text = f"Amtrak {2000 + i} " + " ".join(f"w{i}x{j}" for j in range(100))
        ids.append(said(session, 59.9 - i * 0.35, text).id)
    result = build_digest_input(session, 1, NOW)
    kept = [r["id"] for g in result["groups"] for r in g["rows"]]
    assert result["stats"]["omitted"] == 160 - len(kept) > 0
    assert kept == ids[160 - len(kept) :]  # the newest survive
    assert sum(len(r["text"]) for g in result["groups"] for r in g["rows"]) <= CAP_1H_CHARS
    assert result["stats"]["with_text"] == 160


def test_the_same_rows_give_the_same_hash(session):
    seed_recordings(session, NOW)
    one = build_digest_input(session, 3, NOW)
    two = build_digest_input(session, 3, NOW)
    assert one["input_hash"] == two["input_hash"]
    said(session, 1, "A new transmission.")
    assert build_digest_input(session, 3, NOW)["input_hash"] != one["input_hash"]
    assert build_digest_input(session, 1, NOW)["input_hash"] != one["input_hash"]


def test_recordings_lists_every_row_id_with_its_full_time(session):
    said(session, 40, "Tower call one.")
    said(session, 30, "CSX call.", freq="csx-road")
    said(session, 20, "Tower call two.")
    result = build_digest_input(session, 1, NOW)
    row_ids = {r["id"] for g in result["groups"] for r in g["rows"]}
    assert {r["id"] for r in result["recordings"]} == row_ids and len(result["recordings"]) == 3
    entry = next(r for r in result["recordings"] if r["freq"] == "csx-road")
    assert entry == {"id": entry["id"], "time": "2026-11-22T13:35:09-05:00", "freq": "csx-road", "label": "CSX ROAD"}
    # not hashed: the hash depends on groups only
    import hashlib
    import json

    canonical = json.dumps(result["groups"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert result["input_hash"] == hashlib.sha256(canonical.encode()).hexdigest()
