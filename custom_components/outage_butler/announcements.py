"""Announced outages: from any calendar, sensor or iCal address."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

import aiohttp
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from ical.calendar_stream import IcsCalendarStream
from ical.exceptions import CalendarParseError

from .const import CONF_ALL_DAY, CONF_FILTER, CONF_ICS, CONF_SOURCES

_LOGGER = logging.getLogger(__name__)

LOOK_AHEAD = timedelta(days=14)
ICS_INTERVAL = timedelta(minutes=30)
MAX_BYTES = 5_000_000
# a report without an end is forgotten after this time
_FORGET = timedelta(hours=24)

# names used for the start and the end by known outage integrations
_TIMES = (
    ("start", "end"),
    ("start_time", "end_time"),
    ("start_date", "end_date"),
    ("startDate", "endDate"),
    ("next_start", "next_end"),
    ("next_outage_start", "next_outage_end"),
    ("planned_outage_start_date", "planned_outage_end_date"),
)
_TEXTS = ("summary", "description", "message", "next_message", "reason", "title")
_CANCELLED = ("cancelled", "canceled", "revoked")


class SourceError(Exception):
    """A source could not be read."""


@dataclass(frozen=True, slots=True)
class OutageWindow:
    """One announced or reported outage. Times always carry a time zone."""

    start: datetime
    end: datetime | None = None
    summary: str = ""
    # set when the start is not known, so a restart does not make it a new outage
    uid: str | None = None

    @property
    def key(self) -> str:
        """Identify the outage between updates and restarts."""
        return self.uid or dt_util.as_utc(self.start).isoformat(timespec="minutes")

    def covers(self, moment: datetime, margin: timedelta = timedelta()) -> bool:
        """Tell if the outage is on at this moment."""
        end = self.end or max(self.start, moment)
        return self.start - margin <= moment <= end + margin


def parse_moment(value: Any) -> datetime | None:
    """Read a date with time; without a zone it is local time."""
    if isinstance(value, str):
        try:
            value = dt_util.parse_datetime(value) if len(value) > 10 else None
        except ValueError:
            return None
    if isinstance(value, datetime):
        return value if value.tzinfo else dt_util.as_utc(value)
    if isinstance(value, date):
        return dt_util.start_of_local_day(value)
    if isinstance(value, (int, float)) and 1e9 < value < 1e13:
        return dt_util.utc_from_timestamp(value / 1000 if value > 1e11 else value)
    return None


def _window(start: Any, end: Any, summary: Any) -> OutageWindow | None:
    """Build a window, or nothing when the times make no sense."""
    first, last = parse_moment(start), parse_moment(end)
    if first is None or (last is not None and last <= first):
        return None
    return OutageWindow(first, last, " ".join(str(summary or "").split())[:200])


def _from_mapping(item: Mapping[str, Any]) -> OutageWindow | None:
    """Read one outage from attributes or a list item."""
    if any(item.get(name) is True for name in _CANCELLED):
        return None
    if str(item.get("status", "")).casefold() in _CANCELLED:
        return None
    text = next((item[name] for name in _TEXTS if item.get(name)), "")
    for start, end in _TIMES:
        if parse_moment(item.get(start)):
            return _window(item[start], item.get(end), text)
    return None


def windows_from_state(state: State) -> list[OutageWindow]:
    """Read outages from any sensor or binary sensor."""
    found = [
        window
        for value in state.attributes.values()
        if isinstance(value, (list, tuple))
        for item in value
        if isinstance(item, Mapping) and (window := _from_mapping(item))
    ]
    if not found and (window := _from_mapping(state.attributes)):
        found = [window]
    if found:
        return found
    if state.domain in ("binary_sensor", "input_boolean"):
        if state.state != STATE_ON:
            return []
        return [OutageWindow(state.last_changed, None, state.name, state.entity_id)]
    window = _window(state.state, None, state.name)
    return [window] if window else []


def read_ics(text: str, now: datetime, all_day: bool) -> list[OutageWindow]:
    """Read the coming events of an iCal file, repeating ones included."""
    try:
        calendar = IcsCalendarStream.calendar_from_ics(text)
        events = list(
            calendar.timeline_tz(dt_util.get_default_time_zone()).overlapping(
                now, now + LOOK_AHEAD
            )
        )
    except (CalendarParseError, ValueError) as err:
        raise SourceError("this is not an iCal file") from err
    return [
        window
        for event in events
        if str(event.status or "").rpartition(".")[2].upper() != "CANCELLED"
        and (all_day or isinstance(event.dtstart, datetime))
        and (
            window := _window(
                event.dtstart, event.end, _join(event.summary, event.description)
            )
        )
    ]


def _join(*parts: str | None) -> str:
    return " – ".join(part for part in parts if part)


async def async_get_ics(hass: HomeAssistant, url: str) -> str:
    """Download the iCal file, with a time limit and a size limit."""
    if url.startswith("webcal://"):
        url = "https://" + url.removeprefix("webcal://")
    try:
        async with async_get_clientsession(hass).get(
            url, timeout=aiohttp.ClientTimeout(total=30)
        ) as response:
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise SourceError("the file is too big")
            return body.decode("utf-8", "replace")
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        # the address may hold a private key, so it stays out of the message
        status = getattr(err, "status", None)
        raise SourceError(f"HTTP {status}" if status else type(err).__name__) from err


def merge(windows: Iterable[OutageWindow]) -> list[OutageWindow]:
    """Join the same outage reported by several sources."""
    result: list[OutageWindow] = []
    for window in sorted(windows, key=lambda item: item.start):
        last = result[-1] if result else None
        if last and (
            window.start <= last.end if last.end else window.start == last.start
        ):
            ends = [end for end in (last.end, window.end) if end]
            result[-1] = replace(
                last,
                end=max(ends) if ends else None,
                summary=last.summary or window.summary,
            )
        else:
            result.append(window)
    return result


class Announcements:
    """Reads all sources and joins the results."""

    def __init__(self, hass: HomeAssistant, options: Mapping[str, Any]) -> None:
        """Store the settings."""
        self.hass = hass
        self.entities: list[str] = list(options[CONF_SOURCES])
        self.errors: dict[str, str] = {}
        self._url: str | None = options.get(CONF_ICS)
        self._all_day: bool = options[CONF_ALL_DAY]
        self._words = [
            word.strip().casefold()
            for word in (options.get(CONF_FILTER) or "").split(",")
            if word.strip()
        ]
        self._windows: dict[str, list[OutageWindow]] = {}
        self._ics_due: datetime | None = None

    async def async_refresh(self) -> None:
        """Read the entities, and the iCal address when it is time."""
        for entity_id in self.entities:
            await self._async_read(entity_id, self._async_entity(entity_id))
        now = dt_util.utcnow()
        if self._url and (self._ics_due is None or now >= self._ics_due):
            self._ics_due = now + ICS_INTERVAL
            await self._async_read("iCal", self._async_ics(self._url))

    async def _async_read(
        self, name: str, reading: Awaitable[list[OutageWindow]]
    ) -> None:
        """Keep the last known outages when a source fails, and say it once."""
        try:
            self._windows[name] = await reading
        except SourceError as err:
            if name not in self.errors:
                _LOGGER.info("Announced outages: cannot read %s: %s", name, err)
            self.errors[name] = str(err)
        else:
            self.errors.pop(name, None)

    async def _async_entity(self, entity_id: str) -> list[OutageWindow]:
        state = self.hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            raise SourceError("not available")
        if state.domain == "calendar":
            return await self._async_calendar(entity_id)
        return windows_from_state(state)

    async def _async_calendar(self, entity_id: str) -> list[OutageWindow]:
        now = dt_util.utcnow()
        try:
            response = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": entity_id,
                    "start_date_time": now,
                    "end_date_time": now + LOOK_AHEAD,
                },
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, ValueError, TimeoutError) as err:
            raise SourceError(str(err) or type(err).__name__) from err
        windows = []
        for event in ((response or {}).get(entity_id) or {}).get("events", []):
            start, end = event["start"], event["end"]
            if len(start) == 10:  # a date only
                if not self._all_day:
                    continue
                start, end = date.fromisoformat(start), date.fromisoformat(end)
            text = _join(event.get("summary"), event.get("description"))
            if window := _window(start, end, text):
                windows.append(window)
        return windows

    async def _async_ics(self, url: str) -> list[OutageWindow]:
        text = await async_get_ics(self.hass, url)
        return await self.hass.async_add_executor_job(
            read_ics, text, dt_util.utcnow(), self._all_day
        )

    def windows(self, now: datetime) -> list[OutageWindow]:
        """Current and future outages of all sources."""
        return merge(
            window
            for windows in self._windows.values()
            for window in windows
            if (window.uid or (window.end or window.start + _FORGET) > now)
            and (
                not self._words
                or any(word in window.summary.casefold() for word in self._words)
            )
        )
