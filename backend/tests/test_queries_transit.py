"""The transit query functions over a fake TransitService: shapes, the no-history note, no transit."""

from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from app.queries import registry
from app.queries import transit as q
from app.queries.registry import ToolError
from app.transit.models import BoardRow, NextStop, StationBoard, Stop, Trip, TripStop, Vehicle
from tests.query_db import NOW

DAY = date(2026, 11, 22)
NOTE = "Live GTFS-RT positions and the published schedule only: no history before now."


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 22, hour, minute, tzinfo=UTC)


VEHICLES = [
    Vehicle(
        id="a1",
        trip_id="amtrak:T2150",
        source="amtrak",
        agency="Amtrak",
        route_name="Northeast Regional",
        train="2150",
        destination="Boston South Station",
        lat=39.3012,
        lon=-76.6123,
        delay_s=420,
        next_stop=NextStop(stop_id="x", name="Baltimore Penn", eta=at(19, 30)),
        age_s=30,
        stale_after_s=120,
    ),
    Vehicle(
        id="m1",
        trip_id="marc:538",
        source="marc",
        agency="MARC",
        route_name="Penn",
        train="538",
        headsign="Union Station",
        lat=39.0,
        lon=-76.8,
        age_s=10,
        stale_after_s=120,
    ),
]
STOPS = [
    TripStop(stop_id="a", name="New York Penn", seq=1, dep_scheduled=at(15), dep_estimated=at(15, 5)),
    TripStop(stop_id="b", name="Baltimore Penn", seq=2, arr_scheduled=at(19, 30), dep_scheduled=at(19, 33)),
    TripStop(stop_id="c", name="Washington Union", seq=3, arr_scheduled=at(20, 20)),
]
TRIP = Trip(
    id="amtrak:T2150",
    source="amtrak",
    agency="Amtrak",
    route_name="Northeast Regional",
    train="2150",
    service_date="2026-11-22",
    stops=STOPS,
)
WAS = Stop(
    id="st:was",
    source="amtrak",
    name="Washington Union Station",
    code="WAS",
    lat=38.9,
    lon=-77.0,
    kind="intercity",
    routes=["amtrak:NEC"],
)
BAL = Stop(
    id="st:bal",
    source="amtrak",
    name="Baltimore Penn Station",
    code="BAL",
    lat=39.3,
    lon=-76.6,
    kind="intercity",
    routes=["amtrak:NEC", "marc:P"],
)


def board_row(train, minute, **more):
    return BoardRow(
        trip_id=train,
        source="amtrak",
        train=train,
        route_name="Northeast Regional",
        agency="Amtrak",
        destination="Boston South Station",
        scheduled=at(19, minute),
        state="upcoming",
        **more,
    )


class FakeTransit:
    """The slice of TransitService the queries use."""

    def __init__(self):
        feed = SimpleNamespace(
            trips={
                "T2150": SimpleNamespace(number="2150", service_id="WK"),
                "T9": SimpleNamespace(number="9", service_id="WK"),
                "Tsun": SimpleNamespace(number="2150", service_id="SUN"),
            },
            services_on=lambda day: {"WK"},
        )
        self.providers = {"amtrak": SimpleNamespace(static=feed, gid=lambda local: f"amtrak:{local}")}
        self.configs = {
            "amtrak": SimpleNamespace(agency="Amtrak", enabled=True),
            "marc": SimpleNamespace(agency="MARC", enabled=True),
            "off": SimpleNamespace(agency="VRE", enabled=False),
        }

    def vehicles(self, now=None, agency=None, bbox=None):
        return [v for v in VEHICLES if not agency or v.agency == agency]

    def trip(self, gid, now=None, day=None, passes=False):
        return TRIP if gid == "amtrak:T2150" else None

    def stops(self, bbox):
        return [WAS, BAL]

    def station(self, gid, now=None, back_min=60, ahead_min=240, on=None, agency=None, source=None, passing=False):
        self.asked = (gid, now, ahead_min)
        if gid != "st:bal":
            return None
        return StationBoard(
            stop=BAL,
            canonical_id="st:bal",
            routes=[],
            departures=[board_row("2150", 40, estimated=at(19, 47))],
            arrivals=[board_row("93", 10)],
        )


@pytest.fixture
def transit():
    return FakeTransit()


def test_list_trains(transit):
    result = q.list_trains(transit, None, None)
    assert result["count"] == 2 and result["note"] == NOTE and not result["truncated"]
    assert [r["train"] for r in result["rows"]] == ["2150", "538"]
    assert result["rows"][0] == {
        "train": "2150",
        "agency": "Amtrak",
        "route": "Northeast Regional",
        "to": "Boston South Station",
        "lat": 39.3012,
        "lon": -76.6123,
        "delay_min": 7,
        "next_stop": "Baltimore Penn",
        "next_at": "2026-11-22T14:30:00-05:00",
        "age_s": 30,
    }
    assert result["rows"][1]["to"] == "Union Station" and result["rows"][1]["delay_min"] is None


def test_list_trains_filters_and_limits(transit):
    assert [r["train"] for r in q.list_trains(transit, "MARC", None)["rows"]] == ["538"]
    assert [r["train"] for r in q.list_trains(transit, None, "2 1 5 0")["rows"]] == ["2150"]
    limited = q.list_trains(transit, None, None, limit=1)
    assert limited["count"] == 1 and limited["truncated"] and limited["omitted"] == 1


def test_get_train(transit):
    result = q.get_train(transit, "2150", DAY)
    assert set(result) == {"number", "running", "now", "trips", "note"}
    assert result["running"] and result["now"]["train"] == "2150" and result["note"] == NOTE
    [trip] = result["trips"]  # the Sunday-only service is not run on this day; the running trip is not repeated
    assert (trip["agency"], trip["from"], trip["to"]) == ("Amtrak", "New York Penn", "Washington Union")
    assert trip["stops"][0] == {
        "stop": "New York Penn",
        "sched": "2026-11-22T10:00:00-05:00",
        "est": "2026-11-22T10:05:00-05:00",
    }
    assert trip["stops"][2]["est"] is None


def test_get_train_not_found(transit):
    result = q.get_train(transit, "9999", DAY)
    assert not result["running"] and result["now"] is None and result["trips"] == []
    assert result["note"].startswith(NOTE) and "No train 9999" in result["note"]


def test_station_board(transit):
    result = q.station_board(transit, "baltimore penn", NOW, 90)
    assert transit.asked == ("st:bal", NOW, 90)
    assert result["station"] == "Baltimore Penn Station" and result["note"] == NOTE
    assert result["at"] == "2026-11-22T14:05:09-05:00"
    assert [(r["kind"], r["train"]) for r in result["rows"]] == [("arrival", "93"), ("departure", "2150")]
    assert set(result["rows"][1]) == {"train", "agency", "route", "to", "sched", "est", "kind"}
    assert result["rows"][0]["est"] is None and result["rows"][1]["est"] is not None
    assert q.station_board(transit, "BAL", NOW, 90)["station"] == "Baltimore Penn Station"  # by code
    assert len(q.station_board(transit, "baltimore", NOW, 90, limit=1)["rows"]) == 1


def test_unknown_station_suggests(transit):
    with pytest.raises(ToolError, match="no station matches 'Baltimor Pen'.*Baltimore Penn Station"):
        q.station_board(transit, "Baltimor Pen", NOW, 90)


def test_no_transit_raises_tool_error(tmp_path):
    from tests.query_db import make_db

    engine, _ = make_db(tmp_path)
    for name, args in [("list_trains", {}), ("get_train", {"number": "1"}), ("station_board", {"station": "BAL"})]:
        outcome = registry.execute(name, args, engine=engine, transit=None, now=NOW)
        assert outcome.is_error and outcome.text == "no transit data"
    engine.dispose()
