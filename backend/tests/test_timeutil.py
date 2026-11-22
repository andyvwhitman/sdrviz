from datetime import UTC, datetime, timedelta

import pytest

from app.timeutil import TZ, local_iso, parse_when, to_db

NOW = datetime(2026, 11, 22, 19, 5, 9, tzinfo=UTC)  # 14:05:09 Eastern


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


def test_now_and_relative():
    assert parse_when("now", NOW) == NOW
    assert parse_when("90m", NOW) == NOW - timedelta(minutes=90)
    assert parse_when("3h", NOW) == NOW - timedelta(hours=3)
    assert parse_when("2d", NOW) == NOW - timedelta(days=2)
    assert parse_when(" 3H ", NOW) == NOW - timedelta(hours=3)


def test_result_is_aware_utc():
    for value in ("now", "3h", "today", "2026-11-01", "2026-11-22T10:00"):
        assert parse_when(value, NOW).utcoffset() == timedelta(0)


def test_today_and_yesterday_are_local_days():
    assert parse_when("today", NOW) == utc(2026, 11, 22, 5)  # midnight EST
    assert parse_when("yesterday", NOW) == utc(2026, 11, 21, 5)
    assert parse_when("today", NOW, end=True) == utc(2026, 11, 23, 5)


def test_today_follows_the_local_date_not_the_utc_one():
    late = utc(2026, 11, 23, 3, 30)  # 22:30 on the 22nd in New York
    assert parse_when("today", late) == utc(2026, 11, 22, 5)


def test_date_start_and_end():
    assert parse_when("2026-11-20", NOW) == utc(2026, 11, 20, 5)
    assert parse_when("2026-11-20", NOW, end=True) == utc(2026, 11, 21, 5)


def test_fall_back_day_is_25_hours():
    start = parse_when("2026-11-01", NOW)
    end = parse_when("2026-11-01", NOW, end=True)
    assert start == utc(2026, 11, 1, 4)  # EDT
    assert end == utc(2026, 11, 2, 5)  # EST
    assert end - start == timedelta(hours=25)


def test_spring_forward_day_is_23_hours():
    start = parse_when("2026-03-08", NOW)
    end = parse_when("2026-03-08", NOW, end=True)
    assert start == utc(2026, 3, 8, 5)  # EST
    assert end == utc(2026, 3, 9, 4)  # EDT
    assert end - start == timedelta(hours=23)


def test_naive_iso_is_eastern():
    assert parse_when("2026-11-22T10:00:00", NOW) == utc(2026, 11, 22, 15)
    assert parse_when("2026-07-04T10:00", NOW) == utc(2026, 7, 4, 14)  # EDT


def test_iso_with_offset_is_kept():
    assert parse_when("2026-11-22T10:00:00+00:00", NOW) == utc(2026, 11, 22, 10)
    assert parse_when("2026-11-22T10:00:00Z", NOW) == utc(2026, 11, 22, 10)


@pytest.mark.parametrize("junk", ["", "soon", "3 weeks", "2026-13-01", "2026-02-30", "-5m", "last tuesday"])
def test_junk_raises(junk):
    with pytest.raises(ValueError):
        parse_when(junk, NOW)


def test_local_iso():
    assert local_iso(utc(2026, 11, 22, 19, 5, 9)) == "2026-11-22T14:05:09-05:00"
    assert local_iso(datetime(2026, 11, 22, 19, 5, 9)) == "2026-11-22T14:05:09-05:00"  # naive is UTC
    assert local_iso(datetime(2026, 7, 4, 16, 0, 0, 123456)) == "2026-07-04T12:00:00-04:00"
    assert local_iso(datetime(2026, 11, 22, 14, 5, tzinfo=TZ)) == "2026-11-22T14:05:00-05:00"


def test_to_db_is_naive_utc():
    assert to_db(datetime(2026, 11, 22, 14, 5, tzinfo=TZ)) == datetime(2026, 11, 22, 19, 5)
    assert to_db(NOW).tzinfo is None
