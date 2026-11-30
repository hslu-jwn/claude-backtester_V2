"""Killzones. Spec: confluences.md › Killzones (ICT rule decisions 9).

New York time, windows [start, end). EDT = UTC-4, EST = UTC-5. Expected times are UTC.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backtester.sessions import KILLZONES, Killzone, in_killzone, killzone_at


def utc(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


def test_constants():
    assert [k.name for k in KILLZONES] == ["asia", "london", "ny_am", "ny_pm"]
    assert isinstance(KILLZONES[0], Killzone)


# (day, name, first UTC instant inside, first UTC instant after)
WINDOWS = [
    ("2026-07-15", "london", "2026-07-15T06:00", "2026-07-15T09:00"),
    ("2026-01-15", "london", "2026-01-15T07:00", "2026-01-15T10:00"),
    ("2026-07-15", "ny_am", "2026-07-15T11:00", "2026-07-15T14:00"),
    ("2026-01-15", "ny_am", "2026-01-15T12:00", "2026-01-15T15:00"),
    ("2026-07-15", "ny_pm", "2026-07-15T17:30", "2026-07-15T20:00"),
    ("2026-01-15", "ny_pm", "2026-01-15T18:30", "2026-01-15T21:00"),
    ("2026-07-15", "asia", "2026-07-16T00:00", "2026-07-16T04:00"),
    ("2026-01-15", "asia", "2026-01-16T01:00", "2026-01-16T05:00"),
]


@pytest.mark.parametrize(("day", "name", "start", "end"), WINDOWS)
def test_start_inclusive_end_exclusive(day, name, start, end):
    from datetime import timedelta

    assert killzone_at(utc(start)) == name
    assert killzone_at(utc(start) - timedelta(minutes=1)) != name
    assert killzone_at(utc(end) - timedelta(minutes=1)) == name
    assert killzone_at(utc(end)) != name


def test_between_windows_is_none():
    assert killzone_at(utc("2026-07-15T10:00")) is None  # 06:00 NY
    assert killzone_at(utc("2026-07-15T15:00")) is None  # 11:00 NY


def test_asia_midnight_boundary():
    assert killzone_at(utc("2026-01-16T04:59")) == "asia"  # 23:59 NY
    assert killzone_at(utc("2026-01-16T05:00")) is None  # 00:00 NY


def test_dst_switch_days_use_that_days_offset():
    # 2026-03-08: US DST starts at 02:00 NY, 07:00 NY is EDT (11:00 UTC)
    assert killzone_at(utc("2026-03-08T10:59")) is None
    assert killzone_at(utc("2026-03-08T11:00")) == "ny_am"
    # 2026-11-01: US DST ends, 07:00 NY is EST (12:00 UTC)
    assert killzone_at(utc("2026-11-01T11:59")) is None
    assert killzone_at(utc("2026-11-01T12:00")) == "ny_am"


def test_naive_datetime_rejected():
    with pytest.raises(ValueError, match="UTC"):
        killzone_at(datetime(2026, 7, 15, 6, 0))


def test_in_killzone():
    assert in_killzone(utc("2026-07-15T06:00"))
    assert not in_killzone(utc("2026-07-15T10:00"))
    assert in_killzone(utc("2026-07-15T06:00"), ["london"])
    assert not in_killzone(utc("2026-07-15T06:00"), ["ny_am"])
