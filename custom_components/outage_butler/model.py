"""Calculations without Home Assistant state, easy to test."""

from __future__ import annotations

from collections import deque
from datetime import datetime, time, timedelta

MAX_RUNTIME = 7 * 24 * 60  # minutes; anything longer is not a useful estimate


def usable_wh(stored: float, soc: float, reserve: float, efficiency: float) -> float:
    """Energy that will really reach the devices."""
    if soc <= reserve or soc <= 0:
        return 0.0
    return stored * (soc - reserve) / soc * efficiency / 100


def runtime_minutes(usable: float | None, load: float | None) -> int | None:
    """Minutes left at this load."""
    if usable is None or load is None or load < 1:
        return None
    minutes = round(usable / load * 60)
    return minutes if minutes <= MAX_RUNTIME else None


def saved_minutes(usable: float | None, load: float | None, power: float) -> int | None:
    """Minutes gained by switching one device off.

    A device that takes (almost) the whole load or more is not supplied by this
    battery, or its reading is of another moment, so there is nothing to promise.
    """
    now = runtime_minutes(usable, load)
    if now is None or load is None or power < 1 or power > load * 0.95:
        return None
    then = runtime_minutes(usable, load - power)
    return None if then is None else then - now


class RollingAverage:
    """Average of regular samples from the last minutes."""

    def __init__(self, window: timedelta) -> None:
        """Initialize."""
        self._window = window
        self._samples: deque[tuple[datetime, float]] = deque()

    def add(self, now: datetime, value: float) -> None:
        """Add a sample and forget the old ones."""
        self._samples.append((now, value))
        while self._samples[0][0] < now - self._window:
            self._samples.popleft()

    def clear(self) -> None:
        """Start again."""
        self._samples.clear()

    @property
    def value(self) -> float | None:
        """Return the average."""
        if not self._samples:
            return None
        return sum(value for _, value in self._samples) / len(self._samples)


def quiet_until(now: datetime, start: time, end: time) -> datetime | None:
    """End of the quiet hours when they are on now. Expects local time."""
    if start == end:
        return None
    today_end = now.replace(
        hour=end.hour, minute=end.minute, second=end.second, microsecond=0
    )
    clock = now.time()
    if start < end:
        return today_end if start <= clock < end else None
    if clock >= start:
        return today_end + timedelta(days=1)
    return today_end if clock < end else None


def ups_has_grid(status: str) -> bool | None:
    """Read NUT (OL / OB DISCHRG), apcupsd (ONLINE / ONBATT) and plain text."""
    text = status.lower()
    words = set(text.replace(",", " ").split())
    if "ob" in words or any(
        part in text for part in ("on battery", "onbatt", "on_battery", "power fail")
    ):
        return False
    if words & {"ol", "online", "on_line", "charging", "charged", "full"} or (
        "on line" in text or "on mains" in text
    ):
        return True
    if "discharging" in words or "discharge" in words:
        return False
    return None
