"""What the transit API returns (see docs/transit-api.md). Ids are "<source>:<gtfs id>" so sources never collide."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, computed_field, model_validator

ON_TIME_S = 120  # |delay| under two minutes counts as on time
SUSPECT_LATE_S = 12 * 3600  # a delay beyond this late is flagged (a real 6 hour delay is not)
SUSPECT_EARLY_S = 30 * 60  # ...and one beyond this early: trains do not run half an hour ahead


def is_suspect(delay_s: int | None) -> bool:
    return delay_s is not None and (delay_s > SUSPECT_LATE_S or delay_s < -SUSPECT_EARLY_S)


def delay_status(delay_s: int | None) -> Literal["on_time", "late", "early", "unknown"]:
    if delay_s is None:
        return "unknown"
    if abs(delay_s) < ON_TIME_S:
        return "on_time"
    return "late" if delay_s > 0 else "early"


class NextStop(BaseModel):
    stop_id: str
    name: str
    eta: datetime | None = None
    scheduled: datetime | None = None


class Vehicle(BaseModel):
    id: str
    trip_id: str | None = None
    source: str
    agency: str
    route_id: str | None = None
    route_name: str | None = None
    train: str | None = None
    headsign: str | None = None
    origin: str | None = None
    destination: str | None = None
    lat: float
    lon: float
    bearing: float | None = None  # degrees clockwise from north
    speed_mph: float | None = None
    delay_s: int | None = None  # positive = late
    status: Literal["on_time", "late", "early", "unknown"] = "unknown"
    next_stop: NextStop | None = None
    next_stop_unavailable: str | None = None  # why `next_stop` is null: "no stop data" or "terminated"
    position: Literal["realtime", "estimated"] = "realtime"
    updated: datetime | None = None
    age_s: int | None = None
    stale_after_s: int  # its source's threshold: a position older than this is stale

    @computed_field
    @property
    def stale(self) -> bool:
        return self.age_s is not None and self.age_s > self.stale_after_s

    @computed_field
    @property
    def delay_suspect(self) -> bool:
        """The delay is implausible (over 12 h late or 30 min early). Never clamped: it is only flagged."""
        return is_suspect(self.delay_s)


class TripStop(BaseModel):
    stop_id: str
    name: str
    seq: int
    arr_scheduled: datetime | None = None
    arr_estimated: datetime | None = None
    dep_scheduled: datetime | None = None
    dep_estimated: datetime | None = None
    delay_s: int | None = None
    track: str | None = None
    state: Literal["passed", "current", "next", "upcoming", "skipped"] = "upcoming"
    state_basis: Literal["position", "clock"] = "clock"  # position = from the train's fresh position; clock = estimated
    kind: Literal["stop", "pass"] = "stop"  # "pass": the train runs through without stopping (`?passes=1` only)
    pass_scheduled: datetime | None = None  # a pass entry's approximate time (arr_* and dep_* are null then)
    pass_estimated: datetime | None = None
    approx: bool = False  # true for every pass entry: the time is interpolated, not published


class Alert(BaseModel):
    header: str
    description: str | None = None
    url: str | None = None
    routes: list[str] = []  # namespaced route ids
    stops: list[str] = []  # namespaced stop ids
    start: datetime | None = None
    end: datetime | None = None


class Trip(BaseModel):
    id: str
    source: str
    agency: str
    route_id: str | None = None
    route_name: str | None = None
    train: str | None = None
    headsign: str | None = None
    service_date: str
    vehicle: Vehicle | None = None
    stops: list[TripStop]
    alerts: list[Alert] = []  # service alerts for this trip's route or stops


class Stop(BaseModel):
    id: str
    source: str
    name: str
    code: str | None = None  # Amtrak station code ("WAS"), when the station has one
    short_name: str | None = None  # "Washington Union": for tight spaces, set for curated station groups
    lat: float
    lon: float
    kind: Literal["intercity", "commuter"]
    routes: list[str]
    sources: list[str] = []  # the sources behind it: [source], or every member's source for a station group

    @model_validator(mode="after")
    def _default_sources(self) -> "Stop":
        if not self.sources:
            self.sources = [self.source]
        return self


class Line(BaseModel):
    id: str
    source: str
    agency: str
    route_id: str
    name: str
    short_name: str | None = None
    color: str | None = None
    kind: Literal["intercity", "commuter"]
    coords: list[list[list[float]]]


class RouteBrief(BaseModel):
    id: str
    name: str
    short_name: str | None = None
    color: str | None = None
    agency: str


class BoardRow(BaseModel):
    trip_id: str
    source: str
    train: str | None = None
    route_name: str | None = None
    agency: str
    headsign: str | None = None  # departures: destination; arrivals: origin
    origin: str | None = None  # station name where the trip begins (every row)
    destination: str | None = None  # station name where the trip ends (every row)
    scheduled: datetime
    estimated: datetime | None = None
    delay_s: int | None = None
    track: str | None = None
    state: Literal["passed", "upcoming", "cancelled"]
    state_basis: Literal["position", "clock"] = "clock"  # position = from the train's fresh position; clock = estimated
    added: bool = False  # realtime shows this train but the schedule has no such trip
    direction: Literal["N", "E", "S", "W"] | None = None  # the way the train heads through the station

    @computed_field
    @property
    def delay_suspect(self) -> bool:
        """Same rule as Vehicle.delay_suspect."""
        return is_suspect(self.delay_s)


class PassRow(BaseModel):
    """A train that runs through a station without stopping (listed apart from departures and arrivals)."""

    trip_id: str
    source: str
    train: str | None = None
    route_name: str | None = None
    agency: str
    headsign: str | None = None
    origin: str | None = None
    destination: str | None = None
    scheduled: datetime  # approximate: interpolated along the track
    estimated: datetime | None = None
    delay_s: int | None = None
    state: Literal["passed", "upcoming"]
    state_basis: Literal["position", "clock"] = "clock"
    direction: Literal["N", "E", "S", "W"] | None = None  # the way the train heads through the station
    approx: bool = True


class StationBoard(BaseModel):
    stop: Stop
    canonical_id: str  # the id to address this station by: its group (`st:was`), else the stop's own id
    routes: list[RouteBrief]
    departures: list[BoardRow]
    arrivals: list[BoardRow]
    passing: list[PassRow] = []  # only with `?passing=1`; never mixed into departures or arrivals
    alerts: list[Alert] = []


class StationSuggestion(BaseModel):
    """Two stations of different sources that may be one (a proposal for Settings, never applied)."""

    a: Stop
    b: Stop
    distance_m: int
    reason: Literal["name", "distance"]  # same name within 1 km, or just within 800 m


class MergeMember(BaseModel):
    source: str
    stop_id: str  # the source's own station id (`<source>:<stop_id>` is what the API calls it)
    name: str
    distance_m: int  # from the group's position
    method: Literal["curated", "auto"]


class MergeGroup(BaseModel):
    id: str  # "st:was"
    code: str
    name: str
    short_name: str | None = None
    lat: float
    lon: float
    members: list[MergeMember]


class Merges(BaseModel):
    """Every station group with how each member got in, plus pairs of ungrouped stations that may be one."""

    radius_m: int
    groups: list[MergeGroup]
    suggestions: list[StationSuggestion]


class RouteInfo(BaseModel):
    id: str
    source: str
    agency: str
    name: str
    short_name: str | None = None
    color: str | None = None
    kind: Literal["intercity", "commuter"]


class TimetableStop(BaseModel):
    stop_id: str
    name: str


class TimetableTrip(BaseModel):
    trip_id: str
    train: str | None = None
    times: list[datetime | None]


class TimetableDirection(BaseModel):
    id: int
    headsign: str
    stops: list[TimetableStop]
    trips: list[TimetableTrip]


class Timetable(BaseModel):
    route: RouteInfo
    directions: list[TimetableDirection]


# --- the app-place board (/transit/stations/{place_id}/board), unchanged ---------------------------------


class BoardEntry(BaseModel):
    agency: str
    route: str | None = None
    train: str | None = None
    headsign: str | None = None
    origin: str | None = None  # where the trip began, for arrivals
    event: str  # "departure", or "arrival" at a trip's last stop
    scheduled: datetime
    estimated: datetime | None = None  # None until the agency publishes a realtime estimate
    delay_s: int | None = None
    track: str | None = None
    status: str  # scheduled, on time, delayed, departed, arrived, cancelled


class Board(BaseModel):
    place_id: str
    name: str
    generated: datetime
    upcoming: list[BoardEntry]
    departed: list[BoardEntry]
    sources: list[str]  # source ids that serve this place
    attribution: list[str] = []


# --- trains passing a spot (/transit/approaching, docs/transit-api.md "Approaching") -----------------------------


class SpotStation(BaseModel):
    """The station on the train's line nearest the spot, and what this train does there."""

    id: str
    name: str
    distance_m: int  # straight line from the spot
    stops: bool  # the train calls here (false: it runs through)
    role: Literal["origin", "terminus", "stop", "pass"]  # origin: DEPARTS; terminus: ends here
    scheduled: datetime | None = None
    eta: datetime | None = None  # scheduled plus the delay known at that point
    delay_s: int | None = None


class SpotDirection(BaseModel):
    bearing: float | None = None  # degrees clockwise from north, the train's travel direction at the spot
    cardinal: str | None = None  # N, NE, E ... NW
    label: str | None = None  # NB, SB, EB or WB, one per trip (origin to terminal), not the bearing at the spot
    toward: str | None = None  # the station the trip ends at


class SpotVehicle(BaseModel):
    lat: float
    lon: float
    speed_mph: float | None = None
    age_s: int | None = None
    stale: bool = False  # a real fix older than 90 s
    position: Literal["realtime", "estimated"] = "realtime"
    next_stop: str | None = None


class SpotBetween(BaseModel):
    """The two stops the spot lies between on this trip."""

    previous: str
    next: str


class ApproachingTrain(BaseModel):
    key: str  # trip + service day: a stable list key
    trip_id: str | None = None  # works with /transit/trips/{id}
    vehicle_id: str | None = None  # null while the train is not running yet
    source: str
    agency: str
    train: str | None = None
    route_id: str | None = None
    route_name: str | None = None
    line: str | None = None  # a short name that tells lines apart: "MARC Camden", "MARC Penn", "Acela"
    headsign: str | None = None
    origin: str | None = None
    destination: str | None = None
    state: Literal["approaching", "at_spot", "passed", "unknown"]
    eta: datetime | None = None  # when the train is nearest the spot (passed: when it was); null: not computable
    eta_in_s: int | None = None  # negative once passed
    scheduled: datetime | None = None  # the timetable time at the spot; null for trains that have no timetable
    delay_s: int | None = None  # eta minus scheduled: always agrees with `eta`
    status: Literal["on_time", "late", "early", "unknown"] = "unknown"
    basis: Literal["live", "estimated", "stale", "schedule"]  # how good the data behind the row is
    eta_basis: Literal["realtime", "schedule", "position"]  # how `eta` was worked out
    pass_distance_m: int  # how far the track passes from the spot
    to_go_km: float | None = None  # along the track, approaching trains with a usable position
    station: SpotStation | None = None
    between: SpotBetween | None = None
    direction: SpotDirection
    vehicle: SpotVehicle | None = None

    @computed_field
    @property
    def delay_suspect(self) -> bool:
        return is_suspect(self.delay_s)


class NearestLine(BaseModel):
    id: str
    name: str
    agency: str
    source: str
    distance_m: int
    lat: float  # the nearest point on the line
    lon: float


class ApproachSource(BaseModel):
    id: str
    agency: str
    state: Literal["ok", "warming", "error", "lines"]
    rt_age_s: int | None = None
    trains: int = 0  # rows this source contributed


class ApproachMeta(BaseModel):
    sources: list[ApproachSource]
    window_from: datetime
    window_to: datetime
    truncated: bool = False  # more rows matched than `limit`


class ApproachPosition(BaseModel):
    lat: float
    lon: float
    radius_km: float
    nearest_line: NearestLine | None = None  # within 25 km, else null


class Approaching(BaseModel):
    generated: datetime
    position: ApproachPosition
    trains: list[ApproachingTrain]
    meta: ApproachMeta
