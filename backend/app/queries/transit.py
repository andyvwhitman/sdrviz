"""Live trains and the published schedule, from the in-memory TransitService (lane Q). No position history."""

from datetime import date, datetime

from ..transit import TransitService


def list_trains(transit: TransitService, agency: str | None, number: str | None, limit: int = 30) -> dict:
    raise NotImplementedError("lane Q")


def get_train(transit: TransitService, number: str, day: date) -> dict:
    raise NotImplementedError("lane Q")


def station_board(transit: TransitService, station: str, at: datetime, ahead_min: int, limit: int = 15) -> dict:
    raise NotImplementedError("lane Q")
