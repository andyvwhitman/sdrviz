"""The recording query functions on the seed rows: shapes, noise, caps, windows, DST."""

import json
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session

from app.queries import recordings, status
from app.queries.common import MAX_RESULT_CHARS, fit, resolve_frequencies
from app.queries.registry import ToolError
from tests.query_db import NOW, make_db
from tests.recording_factory import add_recording, seed_recordings

LOCAL = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")
ROW_KEYS = {"id", "time", "dur_s", "freq", "label", "node", "text", "text_truncated"}
ENVELOPE = {"count", "truncated", "omitted", "window", "pending", "noise_dropped", "note", "rows"}


@pytest.fixture
def session(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        seed_recordings(session, NOW)
        yield session
    engine.dispose()


def everything(session):
    return dict(since=NOW - timedelta(hours=5), until=NOW, frequency_ids=None)


def test_list_frequencies(session):
    rows = recordings.list_frequencies(session)["rows"]
    assert [r["id"] for r in rows] == ["amtk-k-tower", "csx-road", "amtk-wash-term"]  # by MHz
    assert set(rows[0]) == {"id", "label", "mhz", "aar", "railroad", "use", "line", "nodes", "enabled"}
    assert rows[0]["nodes"] == ["SDR-01"] and rows[0]["enabled"] is True
    assert rows[1]["nodes"] == [] and rows[1]["enabled"] is False


def test_list_transmissions_drops_and_counts_noise(session):
    result = recordings.list_transmissions(
        session, order="oldest", include_noise=False, limit=50, **everything(session)
    )
    assert set(result) >= ENVELOPE
    assert "match" not in result
    texts = [r["text"] for r in result["rows"]]
    assert "Thank you." not in texts and "We'll be right back." not in texts
    assert "Roger." in texts and "Copy that." in texts  # real speech stays
    assert result["noise_dropped"] == 3  # Thank you. x2 and We'll be right back.
    assert result["pending"] == 1  # the one still waiting for a transcript
    assert all(set(r) == ROW_KEYS and LOCAL.match(r["time"]) for r in result["rows"])
    assert result["rows"][0]["time"] < result["rows"][-1]["time"]
    assert result["rows"][0]["node"] == "SDR-01" and result["rows"][0]["label"] == "K TOWER"
    assert result["window"]["until"].endswith("-05:00")
    assert result["count"] == len(result["rows"]) and not result["truncated"]


def test_include_noise_keeps_phantoms(session):
    result = recordings.list_transmissions(session, order="newest", include_noise=True, limit=50, **everything(session))
    assert "Thank you." in [r["text"] for r in result["rows"]]
    assert result["noise_dropped"] == 0
    assert result["rows"][0]["time"] > result["rows"][-1]["time"]


def test_limit_reports_omitted(session):
    result = recordings.list_transmissions(session, order="oldest", include_noise=False, limit=5, **everything(session))
    assert result["count"] == 5 and result["truncated"] and result["omitted"] > 0


def test_frequency_filter(session):
    result = recordings.list_transmissions(session, NOW - timedelta(hours=5), NOW, ["csx-road"], "oldest", False, 50)
    assert {r["freq"] for r in result["rows"]} == {"csx-road"}


def test_search_finds_spoken_numbers_and_ranks(session):
    result = recordings.search_transcripts(session, "2216", None, NOW, None, "relevance", 25)
    assert ENVELOPE | {"match"} <= set(result)
    assert result["match"] == "all"
    assert result["count"] == 3  # "2216" twice and "2 2 1 6" once
    assert result["window"]["since"] is None


def test_search_retries_with_any_term(session):
    result = recordings.search_transcripts(session, "brake zebra", None, NOW, None, "newest", 25)
    assert result["match"] == "any" and result["count"] == 1
    assert "brake set" in result["rows"][0]["text"]


def test_search_never_returns_noise_and_survives_hostile_text(session):
    result = recordings.search_transcripts(session, 'thank "you" -- NEAR(', None, NOW, None, "oldest", 25)
    assert not {"Thank you.", "We'll be right back."} & {r["text"] for r in result["rows"]}
    assert result["noise_dropped"] >= 1
    with pytest.raises(ToolError, match="no searchable words"):
        recordings.search_transcripts(session, "-- ::", None, NOW, None, "oldest", 25)


def test_search_time_and_frequency_bounds(session):
    result = recordings.search_transcripts(
        session, "Landover", NOW - timedelta(minutes=100), NOW, ["amtk-k-tower"], "oldest", 25
    )
    assert [r["freq"] for r in result["rows"]] == ["amtk-k-tower"] * 2
    assert result["rows"][0]["time"] < result["rows"][1]["time"]
    recent = recordings.search_transcripts(session, "Landover", NOW - timedelta(minutes=50), NOW, None, "oldest", 25)
    assert recent["count"] == 1
    other = recordings.search_transcripts(session, "Landover", None, NOW, ["csx-road"], "oldest", 25)
    assert other["count"] == 0


def test_get_recordings(session):
    ids = [
        r["id"]
        for r in recordings.list_transmissions(
            session, order="oldest", include_noise=False, limit=3, **everything(session)
        )["rows"]
    ]
    result = recordings.get_recordings(session, [ids[1], 999_999, ids[0]])
    assert [r["id"] for r in result["rows"]] == [ids[1], ids[0]]
    assert result["missing"] == [999_999]
    row = result["rows"][0]
    assert set(row) == ROW_KEYS | {"mhz", "aar", "audio", "state"}
    assert row["audio"] is True and isinstance(row["mhz"], float)


def test_full_text_is_longer_than_list_text(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        long = add_recording(
            session, transcript=" ".join(f"word{i}" for i in range(150)), started_at=NOW - timedelta(minutes=5)
        )
        row = recordings.list_transmissions(session, NOW - timedelta(hours=1), NOW, None, "oldest", False, 5)["rows"][0]
        assert len(row["text"]) == 280 and row["text_truncated"]
        full = recordings.get_recordings(session, [long.id])["rows"][0]
        assert len(full["text"]) == len(long.transcript) and not full["text_truncated"]


def test_get_conversation_stays_on_one_frequency(session):
    anchor = recordings.search_transcripts(session, "brake set", None, NOW, None, "relevance", 5)["rows"][0]
    result = recordings.get_conversation(session, anchor["id"], 600)
    assert result["anchor"] == anchor["id"]
    assert {r["freq"] for r in result["rows"]} == {anchor["freq"]}
    assert anchor["id"] in [r["id"] for r in result["rows"]]
    assert len(result["rows"]) > 1
    times = [r["time"] for r in result["rows"]]
    assert times == sorted(times)
    near = recordings.get_conversation(session, anchor["id"], 10)
    assert [r["id"] for r in near["rows"]] == [anchor["id"]]


def test_get_conversation_unknown_id(session):
    with pytest.raises(ToolError, match="no recording 123456"):
        recordings.get_conversation(session, 123456, 120)


def test_unknown_frequency_names_valid_ids(session):
    with pytest.raises(ToolError, match="amtk-k-tower, amtk-wash-term, csx-road"):
        resolve_frequencies(session, ["nope"])


def test_frequencies_resolve_by_id_label_and_mhz(session):
    assert resolve_frequencies(session, ["K tower", "161.1", "CSX-ROAD", "160.29 MHz"]) == [
        "amtk-k-tower",
        "amtk-wash-term",
        "csx-road",
    ]


def test_activity_stats_by_frequency(session):
    result = recordings.activity_stats(session, NOW - timedelta(hours=5), NOW, "frequency")
    assert set(result) == {"window", "group_by", "totals", "groups"}
    assert set(result["totals"]) == {"tx", "airtime_s", "with_text", "noise", "empty", "pending"}
    totals = result["totals"]
    assert totals["tx"] == sum(g["tx"] for g in result["groups"]) == 40
    assert totals["noise"] == 3 and totals["empty"] == 1 and totals["pending"] == 1
    assert totals["tx"] == totals["with_text"] + totals["noise"] + totals["empty"] + totals["pending"]
    assert [g["tx"] for g in result["groups"]] == sorted((g["tx"] for g in result["groups"]), reverse=True)
    group = result["groups"][0]
    assert set(group) == {"key", "label", "tx", "airtime_s", "with_text", "first", "last"}
    assert LOCAL.match(group["first"]) and group["first"] <= group["last"]


def test_activity_stats_by_node_and_hour(session):
    by_node = recordings.activity_stats(session, NOW - timedelta(hours=5), NOW, "node")
    assert [g["key"] for g in by_node["groups"]] == ["SDR-01"]
    by_hour = recordings.activity_stats(session, NOW - timedelta(hours=5), NOW, "hour")
    keys = [g["key"] for g in by_hour["groups"]]
    assert keys == sorted(keys) and all(re.fullmatch(r"2026-11-22T\d\d:00-05:00", k) for k in keys)
    assert sum(g["tx"] for g in by_hour["groups"]) == 40


def test_activity_stats_hours_across_the_fall_back(tmp_path):
    """2026-11-01: the clocks go back at 02:00 EDT, so local 01:00 happens twice and the day has 25 hours."""
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        first = datetime(2026, 11, 1, 4, 0, tzinfo=UTC)  # 00:00 EDT
        for hour in range(25):
            add_recording(session, started_at=first + timedelta(hours=hour, minutes=30), transcript="Roger.")
        result = recordings.activity_stats(session, first, first + timedelta(hours=25), "hour")
    keys = [g["key"] for g in result["groups"]]
    assert len(keys) == 25 and len(set(keys)) == 25
    assert keys[0] == "2026-11-01T00:00-04:00" and keys[1] == "2026-11-01T01:00-04:00"
    assert keys[2] == "2026-11-01T01:00-05:00" and keys[-1] == "2026-11-01T23:00-05:00"


def test_window_edges_across_the_spring_forward(tmp_path):
    """2026-03-08 is a 23-hour day: a window of the local day holds the rows between its two local midnights."""
    from app.timeutil import parse_when

    engine, _ = make_db(tmp_path)
    now = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
    start, end = parse_when("2026-03-08", now), parse_when("2026-03-08", now, end=True)
    assert end - start == timedelta(hours=23)
    with Session(engine) as session:
        add_recording(session, started_at=start - timedelta(minutes=1), transcript="Roger.")  # the day before
        inside = add_recording(session, started_at=start + timedelta(hours=22, minutes=59), transcript="Copy.")
        add_recording(session, started_at=end, transcript="Over.")  # the day after
        rows = recordings.list_transmissions(session, start, end, None, "oldest", False, 50)["rows"]
    assert [r["id"] for r in rows] == [inside.id]
    assert rows[0]["time"].endswith("-04:00")


def test_system_status(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        seed_recordings(session, NOW)
        add_recording(session, started_at=NOW - timedelta(days=3), transcript="old")
        result = status.system_status(session, None, NOW)
    assert result["now"] == "2026-11-22T14:05:09-05:00" and result["timezone"] == "America/New_York"
    assert result["recordings"] == {"total": 41, "done": 39, "empty": 1, "pending": 1, "failed": 0}
    assert result["last_24h"] == 40
    assert result["recording_since"] < result["latest_recording"]
    assert result["nodes"] == [{"id": "n1", "name": "SDR-01", "last_seen": "2026-11-22T14:05:09-05:00"}]
    assert result["transit_sources"] == []


# --- caps ---------------------------------------------------------------------------------------------------------


def test_500_rows_report_truncated(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        for i in range(500):
            add_recording(session, started_at=NOW - timedelta(minutes=500 - i), transcript=f"Amtrak {2000 + i} clear.")
        result = recordings.list_transmissions(session, NOW - timedelta(hours=24), NOW, None, "oldest", False, 50)
    assert result["count"] == 50 and result["truncated"] and result["omitted"] == 450


def test_fit_drops_rows_from_the_end_to_stay_under_the_cap(tmp_path):
    engine, _ = make_db(tmp_path)
    with Session(engine) as session:
        ids = [
            add_recording(session, transcript=f"Amtrak {2000 + i} " + " ".join(f"w{j}" for j in range(450))).id
            for i in range(20)
        ]
        result = recordings.get_recordings(session, ids)
    assert len(json.dumps(result, separators=(",", ":"))) > MAX_RESULT_CHARS  # 20 x 2,000 characters
    fitted = fit(result)
    assert fitted["truncated"] and 0 < fitted["count"] < 20 and fitted["count"] == len(fitted["rows"])
    assert fitted["omitted"] == 20 - fitted["count"]
    assert [r["id"] for r in fitted["rows"]] == ids[: fitted["count"]]
    assert fitted["hint"] == "narrow the time window or add frequency_ids"
    assert len(json.dumps(fitted, separators=(",", ":"), ensure_ascii=False)) <= MAX_RESULT_CHARS


def test_fit_leaves_small_results_alone():
    small = {"count": 1, "truncated": False, "omitted": 0, "rows": [{"id": 1}]}
    assert fit(small) is small
