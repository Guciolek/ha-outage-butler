"""Calculations."""

from datetime import UTC, datetime, time, timedelta

import pytest

from custom_components.outage_butler.messages import TEXTS, duration
from custom_components.outage_butler.model import (
    RollingAverage,
    quiet_until,
    runtime_minutes,
    saved_minutes,
    ups_has_grid,
    usable_wh,
)

NOW = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)


def test_runtime():
    # 1000 Wh, half full, 10% stays in the battery, 80% reaches the devices
    usable = usable_wh(500, 50, 10, 80)
    assert usable == pytest.approx(320)
    assert runtime_minutes(usable, 160) == 120
    assert runtime_minutes(usable, 0) is None
    assert runtime_minutes(None, 100) is None
    assert usable_wh(80, 8, 10, 80) == 0
    assert runtime_minutes(0, 100) == 0


def test_saved_minutes():
    assert saved_minutes(320, 160, 80) == 120
    # takes more than the battery gives, so it is not supplied by this battery
    assert saved_minutes(320, 160, 2000) is None
    assert saved_minutes(320, 160, 0) is None


def test_rolling_average_forgets():
    average = RollingAverage(timedelta(minutes=10))
    assert average.value is None
    average.add(NOW, 1000)
    average.add(NOW + timedelta(minutes=5), 200)
    assert average.value == 600
    average.add(NOW + timedelta(minutes=11), 400)
    assert average.value == 300


@pytest.mark.parametrize(
    ("clock", "expected"),
    [("21:59", None), ("22:00", 16), ("03:00", 15), ("07:00", None)],
)
def test_quiet_over_midnight(clock, expected):
    hour, minute = map(int, clock.split(":"))
    until = quiet_until(NOW.replace(hour=hour, minute=minute), time(22), time(7))
    assert (until and until.day) == expected
    assert until is None or until.hour == 7


def test_quiet_same_day():
    assert quiet_until(NOW, time(11), time(13)) == NOW.replace(hour=13)
    assert quiet_until(NOW, time(13), time(14)) is None
    assert quiet_until(NOW, time(12), time(12)) is None


@pytest.mark.parametrize(
    ("status", "grid"),
    [
        ("OL", True),
        ("OL CHRG", True),
        ("OL DISCHRG", True),
        ("OB DISCHRG", False),
        ("OB DISCHRG LB", False),
        ("Online, Battery Charging", True),
        ("On Battery, Battery Discharging", False),
        ("ONLINE", True),
        ("ONBATT", False),
        ("COMMLOST", None),
        ("something", None),
    ],
)
def test_ups(status, grid):
    assert ups_has_grid(status) is grid


def test_duration():
    assert duration(135) == "2 h 15 min"
    assert duration(120) == "2 h"
    assert duration(0.4) == "0 min"
    assert duration(4 * 24 * 60) == "4 d"


def test_languages_have_the_same_texts():
    assert TEXTS["en"].keys() == TEXTS["pl"].keys()
