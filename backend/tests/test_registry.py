"""execute() for each tool on the seed rows, through a query_only engine, and a bad argument for each."""

import json

import pytest
from sqlmodel import Session

from app.queries.registry import TOOLS, execute
from tests.query_db import NOW, make_db
from tests.recording_factory import seed_recordings
from tests.test_queries_transit import FakeTransit


@pytest.fixture(scope="module")
def ro_engine(tmp_path_factory):
    engine, ro = make_db(tmp_path_factory.mktemp("registry"))
    with Session(engine) as session:
        seed_recordings(session, NOW)
    yield ro
    ro.dispose()
    engine.dispose()


def run(ro_engine, name, args):
    return execute(name, args, engine=ro_engine, transit=FakeTransit(), now=NOW)


GOOD = {
    "system_status": {},
    "list_frequencies": {},
    "search_transcripts": {
        "query": "brake set",
        "since": None,
        "until": None,
        "frequency_ids": None,
        "order": None,
        "limit": 5,
    },
    "list_transmissions": {
        "since": "6h",
        "until": None,
        "frequency_ids": ["K TOWER"],
        "order": None,
        "include_noise": None,
        "limit": 10,
    },
    "get_recordings": {"recording_ids": [1, 2]},
    "get_conversation": {"recording_id": 3, "window_s": None},
    "activity_stats": {"since": "1d", "until": None, "group_by": "hour"},
    "list_trains": {"agency": "Amtrak", "number": None},
    "get_train": {"number": "2150", "day": None},
    "station_board": {"station": "Baltimore Penn", "at": None, "ahead_min": None},
}
BAD = {
    "system_status": {"surprise": 1},
    "list_frequencies": [],
    "search_transcripts": {"query": "!!!"},
    "list_transmissions": {"since": "6h", "until": "now", "frequency_ids": ["nope"]},
    "get_recordings": {"recording_ids": []},
    "get_conversation": {"recording_id": 987654},
    "activity_stats": {"since": "yesterday", "group_by": "colour"},
    "list_trains": {"agency": "Greyhound"},
    "get_train": {"number": None},
    "station_board": {"station": "Nowhereville"},
}


def test_the_tests_cover_every_tool():
    assert set(GOOD) == set(BAD) == set(TOOLS)


@pytest.mark.parametrize("name", list(GOOD))
def test_valid_arguments(ro_engine, name):
    outcome = run(ro_engine, name, GOOD[name])
    assert not outcome.is_error, outcome.text
    assert isinstance(json.loads(outcome.text), dict) and len(outcome.text) <= 24_000
    assert '", "' not in outcome.text and '": ' not in outcome.text  # compact separators


@pytest.mark.parametrize("name", list(BAD))
def test_bad_arguments_are_errors_not_exceptions(ro_engine, name):
    outcome = run(ro_engine, name, BAD[name])
    assert outcome.is_error and outcome.citable == {} and outcome.text


def test_a_window_over_24_hours_is_refused(ro_engine):
    outcome = run(ro_engine, "list_transmissions", {"since": "25h"})
    assert outcome.is_error and "24 hours" in outcome.text


def test_unknown_frequency_names_valid_ids(ro_engine):
    outcome = run(ro_engine, "list_transmissions", BAD["list_transmissions"])
    assert outcome.is_error and "amtk-k-tower" in outcome.text


def test_rows_are_citable(ro_engine):
    outcome = run(ro_engine, "search_transcripts", GOOD["search_transcripts"])
    rows = json.loads(outcome.text)["rows"]
    assert rows and set(outcome.citable) == {r["id"] for r in rows}
    assert outcome.citable[rows[0]["id"]]["label"] == "K TOWER"


def test_the_engine_cannot_write(ro_engine):
    from sqlalchemy.exc import OperationalError
    from sqlmodel import text

    with Session(ro_engine) as session, pytest.raises(OperationalError):
        session.exec(text("DELETE FROM recording"))
