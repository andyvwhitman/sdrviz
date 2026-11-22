"""recording_fts: triggers, backfill, idempotence and safe MATCH strings."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlmodel import Session

from app.db import create_schema, make_engine
from app.queries.fts import ensure_recording_fts, fts_query
from app.recordings.models import Recording
from tests.recording_factory import add_recording

T0 = datetime(2026, 11, 22, 19, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(tmp_path / "t.sqlite")
    create_schema(engine)
    yield engine
    engine.dispose()


def hits(engine, term: str) -> list[int]:
    with engine.connect() as conn:
        found = conn.execute(text("SELECT rowid FROM recording_fts WHERE recording_fts MATCH :q"), {"q": term})
        return sorted(found.scalars())


def test_pending_then_done_is_indexed(engine):
    with Session(engine) as session:
        row = add_recording(session, transcript="", transcript_state="pending")
        assert hits(engine, '"signal"') == []
        db_row = session.get(Recording, row.id)
        db_row.transcript, db_row.transcript_state = "Red signal at the tower.", "done"
        session.add(db_row)
        session.commit()
    assert hits(engine, '"signal"') == [row.id]


def test_a_retranscribed_row_is_reindexed(engine):
    with Session(engine) as session:
        row = add_recording(session, transcript="Red signal at the tower.")
        db_row = session.get(Recording, row.id)
        db_row.transcript = "Holding short of the platform."
        session.add(db_row)
        session.commit()
    assert hits(engine, '"signal"') == []
    assert hits(engine, '"platform"') == [row.id]


def test_delete_removes_the_row(engine):
    with Session(engine) as session:
        row = add_recording(session, transcript="Red signal at the tower.")
        session.delete(session.get(Recording, row.id))
        session.commit()
    assert hits(engine, '"signal"') == []


def test_empty_rows_are_never_indexed(engine):
    with Session(engine) as session:
        add_recording(session, transcript="", transcript_state="empty")
        add_recording(session, transcript="stray words", transcript_state="empty")
    assert hits(engine, '"stray"') == []


def test_backfill_indexes_exactly_the_done_rows(tmp_path):
    engine = make_engine(tmp_path / "old.sqlite")
    create_schema(engine)
    with engine.begin() as conn:  # a database from before sprint 7: no FTS table, no triggers
        for trigger in ("ai", "au", "ad"):
            conn.execute(text(f"DROP TRIGGER recording_fts_{trigger}"))
        conn.execute(text("DROP TABLE recording_fts"))
    states = ["done", "done", "empty", "pending", "failed"]
    with Session(engine) as session:
        for i in range(1000):
            add_recording(
                session,
                started_at=T0 + timedelta(seconds=i),
                transcript=f"track {i}" if states[i % 5] != "empty" else "",
                transcript_state=states[i % 5],
            )
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM sqlite_master WHERE name = 'recording_fts'")).scalar() == 0
    ensure_recording_fts(engine)
    with engine.connect() as conn:
        indexed = conn.execute(text("SELECT COUNT(*) FROM recording_fts WHERE recording_fts MATCH 'track'")).scalar()
        done = conn.execute(text("SELECT COUNT(*) FROM recording WHERE transcript_state = 'done'")).scalar()
    assert indexed == done == 400
    engine.dispose()


def test_ensure_twice_is_a_no_op(engine):
    with Session(engine) as session:
        add_recording(session, transcript="Red signal at the tower.")
    ensure_recording_fts(engine)
    ensure_recording_fts(engine)
    create_schema(engine)
    assert len(hits(engine, '"signal"')) == 1  # not indexed twice
    with engine.connect() as conn:
        names = set(conn.execute(text("SELECT name FROM sqlite_master WHERE type IN ('trigger', 'index')")).scalars())
    assert {"recording_fts_ai", "recording_fts_au", "recording_fts_ad", "ix_recording_freq_started"} <= names


def test_hostile_text_never_breaks_match(engine):
    with Session(engine) as session:
        add_recording(session, transcript="signal 171 x")
    for nasty in ['signal-171: "x', "NEAR(a b)", "a AND OR NOT", '"', "col:sig*", "'; DROP TABLE recording; --"]:
        try:
            expression = fts_query(nasty)
        except ValueError:
            continue
        hits(engine, expression)  # must not raise
    assert hits(engine, fts_query('signal-171: "x')) != []


def test_spoken_and_written_numbers_find_each_other(engine):
    with Session(engine) as session:
        spaced = add_recording(session, transcript="Train 2 2 1 6 is ready.")
        joined = add_recording(session, transcript="Amtrak 2216 on track nine.")
    assert hits(engine, fts_query("2216")) == [spaced.id, joined.id]
    assert hits(engine, fts_query("2 2 1 6")) == [spaced.id, joined.id]


def test_fts_query_shape():
    assert fts_query("brake set") == '"brake" AND "set"'
    assert fts_query("brake set", any_term=True) == '"brake" OR "set"'
    assert fts_query("train 231") == '"train" AND ("231" OR "2 3 1")'
    assert fts_query("the 7") == '"7"'
    with pytest.raises(ValueError):
        fts_query("the of -- ::")
