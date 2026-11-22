"""Live trains and the published schedule, from the in-memory TransitService (lane Q). No position history."""

import difflib
import re
from datetime import UTC, date, datetime

from ..timeutil import local_iso
from ..transit import TransitService
from ..transit.models import BoardRow, PassRow, Stop, Trip, Vehicle
from ..transit.service import WORLD
from .common import fail

NOTE = "Live GTFS-RT positions and the published schedule only: no history before now."
MAX_TRIPS = 6  # scheduled trips returned for one train number
_WORDS = re.compile(r"[a-z0-9]+")


def _iso(moment: datetime | None) -> str | None:
    return local_iso(moment) if moment else None


def _number(value: str) -> str:
    """'2 1 5 0' and 'Train 2150' are both train 2150."""
    return re.sub(r"\D", "", value) or value.strip()


def _train_row(v: Vehicle) -> dict:
    stop = v.next_stop
    return {
        "train": v.train,
        "agency": v.agency,
        "route": v.route_name,
        "to": v.destination or v.headsign,
        "lat": round(v.lat, 4),
        "lon": round(v.lon, 4),
        "delay_min": None if v.delay_s is None else round(v.delay_s / 60),
        "next_stop": stop.name if stop else None,
        "next_at": _iso(stop.eta or stop.scheduled) if stop else None,
        "age_s": v.age_s,
    }


def list_trains(transit: TransitService, agency: str | None, number: str | None, limit: int = 30) -> dict:
    now = datetime.now(UTC)
    vehicles = transit.vehicles(now, agency=agency)
    if number:
        vehicles = [v for v in vehicles if v.train and _number(v.train) == _number(number)]
    vehicles.sort(key=lambda v: (v.agency, v.train or ""))
    rows = [_train_row(v) for v in vehicles[:limit]]
    omitted = len(vehicles) - len(rows)
    return {"count": len(rows), "truncated": omitted > 0, "omitted": omitted, "rows": rows, "note": NOTE}


def _scheduled_trips(transit: TransitService, number: str, day: date, now: datetime) -> list[Trip]:
    """Trips of this number the timetable runs on `day`, from every source's static feed."""
    found: list[Trip] = []
    for provider in transit.providers.values():
        feed = provider.static
        if feed is None:
            continue
        active = feed.services_on(day)
        for trip_id, trip in feed.trips.items():
            runs = trip.number and _number(trip.number) == number and trip.service_id in active
            if runs and (full := transit.trip(provider.gid(trip_id), now, day)):
                found.append(full)
    return found[:MAX_TRIPS]


def _trip_out(trip: Trip) -> dict:
    stops = [
        {
            "stop": s.name,
            "sched": _iso(s.dep_scheduled or s.arr_scheduled),
            "est": _iso(s.dep_estimated or s.arr_estimated),
        }
        for s in trip.stops
    ]
    return {
        "agency": trip.agency,
        "route": trip.route_name,
        "from": stops[0]["stop"] if stops else None,
        "to": stops[-1]["stop"] if stops else trip.headsign,
        "stops": stops,
    }


def get_train(transit: TransitService, number: str, day: date) -> dict:
    now = datetime.now(UTC)
    wanted = _number(number)
    running = [v for v in transit.vehicles(now) if v.train and _number(v.train) == wanted]
    trips = _scheduled_trips(transit, wanted, day, now)
    known = {t.id for t in trips}
    for v in running:  # a running train the timetable does not list (an added trip) still shows its stops
        if v.trip_id and v.trip_id not in known and (live := transit.trip(v.trip_id, now)):
            trips.append(live)
    note = NOTE if running or trips else f"{NOTE} No train {wanted} is running or scheduled on {day.isoformat()}."
    return {
        "number": wanted,
        "running": bool(running),
        "now": _train_row(running[0]) if running else None,
        "trips": [_trip_out(t) for t in trips[:MAX_TRIPS]],
        "note": note,
    }


# --- stations ----------------------------------------------------------------------------------------------------


def _words(text: str) -> list[str]:
    return _WORDS.findall(text.lower())


def _find_station(transit: TransitService, name: str) -> Stop:
    """The station a name or code means: exact code or name first, then every word of the query in the name."""
    stations = transit.stops(WORLD)
    wanted = _words(name)
    if not wanted:
        fail("station is required: a name such as 'Baltimore Penn' or a code such as 'BAL'")

    def names(stop: Stop) -> list[str]:
        return [" ".join(_words(n)) for n in (stop.name, stop.short_name, stop.code) if n]

    exact = [s for s in stations if " ".join(wanted) in names(s)]
    contains = [s for s in stations if all(w in " ".join(names(s)).split() for w in wanted)]
    for candidates in (exact, contains):
        if candidates:
            # prefer a station served by the most routes (the main one), then the shortest name
            return min(candidates, key=lambda s: (-len(s.routes), len(s.name)))
    close = difflib.get_close_matches(" ".join(wanted), [" ".join(_words(s.name)) for s in stations], n=6, cutoff=0.4)
    known = sorted({s.name for s in stations if " ".join(_words(s.name)) in close})
    fail(f"no station matches {name!r}" + (f": did you mean {', '.join(known)}?" if known else ""))


def _board_row(row: BoardRow | PassRow, kind: str) -> dict:
    return {
        "train": row.train,
        "agency": row.agency,
        "route": row.route_name,
        "to": row.destination or row.headsign,
        "sched": _iso(row.scheduled),
        "est": _iso(row.estimated),
        "kind": kind,
    }


def station_board(transit: TransitService, station: str, at: datetime, ahead_min: int, limit: int = 15) -> dict:
    stop = _find_station(transit, station)
    board = transit.station(stop.id, now=at, back_min=0, ahead_min=ahead_min, passing=True)
    if board is None:
        fail(f"no board for {stop.name}")
    entries = [
        *((r, "arrival") for r in board.arrivals),
        *((r, "departure") for r in board.departures),
        *((r, "pass") for r in board.passing),
    ]
    entries = [(r, kind) for r, kind in entries if getattr(r, "state", "upcoming") != "cancelled"]
    entries.sort(key=lambda e: e[0].estimated or e[0].scheduled)
    return {
        "station": board.stop.name,
        "at": local_iso(at),
        "rows": [_board_row(r, kind) for r, kind in entries[:limit]],
        "note": NOTE,
    }
