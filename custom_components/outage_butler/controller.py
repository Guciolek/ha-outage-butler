"""Watches the grid and the batteries and looks after the house in an outage."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    CoreState,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.script import Script, async_validate_actions_config
from homeassistant.helpers.state import async_reproduce_state
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter, PowerConverter

from .announcements import Announcements, OutageWindow
from .const import (
    CONF_AFTER_ACTIONS,
    CONF_CAPACITY,
    CONF_CONSUMERS,
    CONF_CRITICAL,
    CONF_CRITICAL_ACTIONS,
    CONF_EFFICIENCY,
    CONF_ENERGY,
    CONF_ESSENTIAL,
    CONF_EXTRA,
    CONF_FRIDGE_HOURS,
    CONF_GRID_ENTITY,
    CONF_INVERTED,
    CONF_METHOD,
    CONF_NEGATIVE,
    CONF_OUTAGE_DELAY,
    CONF_POWER,
    CONF_PREPARE_ACTIONS,
    CONF_PREPARE_HOURS,
    CONF_QUIET,
    CONF_QUIET_ALLOW,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_RESERVE,
    CONF_RETURN_DELAY,
    CONF_SHED,
    CONF_SOC,
    CONF_TARGETS,
    CONF_THRESHOLD,
    CONF_UNAVAILABLE,
    CONF_WARN_FIRST,
    CONF_WARN_HOURS,
    CONF_WARN_SECOND,
    DEFAULTS,
    DOMAIN,
    EVENT_TEST_ENDED,
    EVENT_TEST_STARTED,
    METHOD_BINARY,
    METHOD_UPS,
    MSG_CRITICAL,
    MSG_EXPECTED,
    MSG_FRIDGE,
    MSG_LOW,
    MSG_OUTAGE,
    MSG_PLANNED,
    MSG_RETURN,
    SUBENTRY_BATTERY,
)
from .messages import Texts, duration
from .model import (
    RollingAverage,
    quiet_until,
    runtime_minutes,
    saved_minutes,
    ups_has_grid,
    usable_wh,
)

_LOGGER = logging.getLogger(__name__)

TICK = timedelta(seconds=30)
ANNOUNCEMENTS_EVERY = timedelta(minutes=5)
AVERAGE = timedelta(minutes=10)
HISTORY = 20
SERVICE_TIMEOUT = 20
# how long to wait for devices that come back late after an outage
RESTORE_FOR = timedelta(minutes=30)
# an outage this close to an announced window counts as the announced one
MARGIN = timedelta(minutes=30)
_MISSING = (STATE_UNAVAILABLE, STATE_UNKNOWN)

type OutageButlerConfigEntry = ConfigEntry[OutageController]


@dataclass(slots=True)
class Battery:
    """Last known values of one battery."""

    name: str
    soc: float | None = None
    stored: float | None = None
    capacity: float | None = None
    usable: float | None = None
    power: float | None = None
    fresh: bool = False


def _time(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None


class OutageController:
    """One group of batteries that supplies the same devices."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, version: str) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry
        self.version = version
        self.options: dict[str, Any] = {**DEFAULTS, **entry.options}
        self.texts = Texts(hass.config.language)
        self.announcements = Announcements(hass, self.options)
        self.windows: list[OutageWindow] = []

        self.outage: dict[str, Any] | None = None
        self.history: list[dict[str, Any]] = []
        self.restore: dict[str, dict[str, Any]] = {}
        self._restore_until: str | None = None
        self._queue: list[dict[str, str]] = []
        self._warned: list[str] = []
        self._prepared: list[str] = []
        self._after_due: str | None = None

        self.grid: bool | None = None
        self.test_until: datetime | None = None
        self.batteries = {
            subentry.subentry_id: Battery(subentry.title)
            for subentry in entry.subentries.values()
            if subentry.subentry_type == SUBENTRY_BATTERY
        }

        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )
        self._average = RollingAverage(AVERAGE)
        self._last_tick: datetime | None = None
        self._next_announcements: datetime | None = None
        self._grid_seen = False
        self._pending: CALLBACK_TYPE | None = None
        self._test_timer: CALLBACK_TYPE | None = None
        self._unsubscribe: list[CALLBACK_TYPE] = []
        self._listeners: list[CALLBACK_TYPE] = []
        self._event_listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._lock = asyncio.Lock()
        self._context = Context()

    # --- life cycle -----------------------------------------------------------

    async def async_start(self) -> None:
        """Continue where Home Assistant left off."""
        saved = await self._store.async_load() or {}
        self.outage = saved.get("outage")
        self.history = saved.get("history", [])
        self.restore = saved.get("restore", {})
        self._restore_until = saved.get("restore_until")
        self._queue = saved.get("queue", [])
        self._warned = saved.get("warned", [])
        self._prepared = saved.get("prepared", [])
        self._after_due = saved.get("after_due")
        if self.outage and (seen := _time(self.outage["seen"])):
            # reloading the integration takes seconds, a dead server much longer
            if dt_util.utcnow() - seen > timedelta(minutes=5):
                self.outage["gap"] = True

        track = async_track_state_change_event
        self._unsubscribe = [
            async_track_time_interval(self.hass, self._async_tick, TICK),
            track(self.hass, self.options[CONF_GRID_ENTITY], self._grid_changed),
        ]
        if self.options[CONF_SHED]:
            self._unsubscribe.append(
                track(self.hass, self.options[CONF_SHED], self._shed_changed)
            )
        if self.announcements.entities:
            self._unsubscribe.append(
                track(
                    self.hass, self.announcements.entities, self._announcement_changed
                )
            )
        self._read_batteries()
        self._sample(dt_util.utcnow())
        self._evaluate()

    async def async_stop(self) -> None:
        """Stop and write down the current state."""
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._unsubscribe = []
        self._cancel_pending()
        if self._test_timer:
            self._test_timer()
            self._test_timer = None
        await self._store.async_save(self._data())

    async def async_forget(self) -> None:
        """Remove the stored state."""
        await self._store.async_remove()

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "outage": self.outage,
            "history": self.history,
            "restore": self.restore,
            "restore_until": self._restore_until,
            "queue": self._queue,
            "warned": self._warned,
            "prepared": self._prepared,
            "after_due": self._after_due,
        }

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(self._data, 1)

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Call this when something changed."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_add_event_listener(
        self, listener: Callable[[str, dict[str, Any]], None]
    ) -> CALLBACK_TYPE:
        """Call this when something happened."""
        self._event_listeners.append(listener)
        return lambda: self._event_listeners.remove(listener)

    @callback
    def _update(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _fire(self, kind: str, data: dict[str, Any] | None = None) -> None:
        for listener in list(self._event_listeners):
            listener(kind, data or {})

    @callback
    def _start_task(self, target: Any, name: str) -> None:
        self.entry.async_create_task(self.hass, target, f"{DOMAIN} {name}")

    # --- readings -------------------------------------------------------------

    def _number(self, entity_id: str | None, unit: str | None = None) -> float | None:
        """Read a number, converted to Wh or W when asked."""
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        if value != value or value in (float("inf"), float("-inf")):
            return None
        own = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if unit and own and own != unit:
            converter = (
                EnergyConverter if unit == UnitOfEnergy.WATT_HOUR else PowerConverter
            )
            if own not in converter.VALID_UNITS:
                return None
            value = converter.convert(value, own, unit)
        return value

    @callback
    def _read_batteries(self) -> None:
        """Read all batteries. A lost connection keeps the last known values."""
        for subentry_id, battery in self.batteries.items():
            data = self.entry.subentries[subentry_id].data
            soc = self._number(data[CONF_SOC])
            battery.fresh = soc is not None
            if soc is not None:
                battery.soc = min(100.0, max(0.0, soc))
                stored = self._number(data.get(CONF_ENERGY), UnitOfEnergy.WATT_HOUR)
                capacity = data.get(CONF_CAPACITY)
                if stored is None and capacity:
                    stored = capacity * battery.soc / 100
                if stored is not None:
                    battery.stored = max(0.0, stored)
                    if capacity:
                        battery.capacity = float(capacity)
                    elif battery.soc >= 1:
                        battery.capacity = battery.stored / battery.soc * 100
                    battery.usable = usable_wh(
                        battery.stored,
                        battery.soc,
                        data[CONF_RESERVE],
                        data[CONF_EFFICIENCY],
                    )
            powers = [
                self._number(entity_id, UnitOfPower.WATT)
                for entity_id in data.get(CONF_POWER, [])
            ]
            if powers and None not in powers:
                sign = -1 if data[CONF_NEGATIVE] else 1
                battery.power = max(0.0, sign * sum(powers))

    def _sum(self, name: str) -> float | None:
        values = [
            value
            for battery in self.batteries.values()
            if (value := getattr(battery, name)) is not None
        ]
        return sum(values) if values else None

    @property
    def soc(self) -> float | None:
        """Charge of all batteries together, weighted by their size."""
        known = [b for b in self.batteries.values() if b.soc is not None]
        if not known:
            return None
        if all(b.capacity for b in known):
            return sum(b.soc * b.capacity for b in known) / sum(
                b.capacity for b in known
            )
        return sum(b.soc for b in known) / len(known)

    @property
    def has_power_sensors(self) -> bool:
        """Tell if the load is measured, not worked out from the charge."""
        return any(
            self.entry.subentries[key].data.get(CONF_POWER) for key in self.batteries
        )

    @property
    def load(self) -> float | None:
        """Average load of the last minutes in watts."""
        if self.has_power_sensors:
            return self._average.value
        # no power sensor, typical for a UPS: use the speed of discharging
        if not self.outage or not (drop := self._drop()):
            return None
        hours = (dt_util.utcnow() - _time(self.outage["start"])).total_seconds() / 3600
        capacity = self._sum("capacity")
        if hours < 1 / 12 or not capacity or drop < capacity * 0.02:
            return None
        return drop * self._efficiency / hours

    @property
    def _efficiency(self) -> float:
        """Average share of the stored energy that reaches the devices."""
        shares = [
            self.entry.subentries[key].data[CONF_EFFICIENCY] / 100
            for key in self.batteries
        ]
        return sum(shares) / len(shares) if shares else 1

    def _drop(self) -> float | None:
        """Energy taken out of the batteries since the start of the outage."""
        stored = self._sum("stored")
        if not self.outage or stored is None or self.outage["start_wh"] is None:
            return None
        return max(0.0, self.outage["start_wh"] - stored)

    @property
    def usable(self) -> float | None:
        """Energy left for the devices in Wh."""
        return self._sum("usable")

    @property
    def runtime(self) -> int | None:
        """Minutes left at the average load."""
        return runtime_minutes(self.usable, self.load)

    @property
    def outage_minutes(self) -> float | None:
        """Length of the current outage."""
        if not self.outage:
            return None
        return (dt_util.utcnow() - _time(self.outage["start"])).total_seconds() / 60

    @property
    def used_wh(self) -> float | None:
        """Energy used in the current outage."""
        if not self.outage:
            return None
        return self.outage["used"] if self.has_power_sensors else self._drop()

    def consumers(self) -> list[dict[str, Any]]:
        """Devices with a power meter, the biggest first."""
        found = []
        for entity_id in self.options[CONF_CONSUMERS]:
            power = self._number(entity_id, UnitOfPower.WATT)
            if power is None or power < 1:
                continue
            found.append(
                {
                    "entity_id": entity_id,
                    "name": self.name(entity_id),
                    "power": round(power),
                    "saves": saved_minutes(self.usable, self.load, power),
                }
            )
        return sorted(found, key=lambda item: -item["power"])

    def name(self, entity_id: str) -> str:
        """Friendly name of an entity."""
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    def _names(self, entity_ids: Iterable[str]) -> str:
        return ", ".join(self.name(entity_id) for entity_id in entity_ids)

    @property
    def grid_readable(self) -> bool:
        """Tell if the entity that shows the grid says anything."""
        return self._read_grid() is not None

    @property
    def status(self) -> str:
        """Overall state for the card."""
        if self.outage:
            return "outage"
        if self.test_until:
            return "test"
        return "no_data" if self.grid is None else "grid"

    # --- grid detection -------------------------------------------------------

    def _read_grid(self) -> bool | None:
        """Tell if the grid is there, None when it cannot be told."""
        options = self.options
        state = self.hass.states.get(options[CONF_GRID_ENTITY])
        if state is None or state.state in _MISSING:
            # a mains powered device that goes silent. Not while starting: then
            # everything is silent for a moment
            lost = (
                options[CONF_UNAVAILABLE]
                and self._grid_seen
                and state is not None
                and state.state == STATE_UNAVAILABLE
                and self.hass.state is CoreState.running
            )
            return False if lost else None
        self._grid_seen = True
        if options[CONF_METHOD] == METHOD_UPS:
            return ups_has_grid(state.state)
        if options[CONF_METHOD] == METHOD_BINARY:
            if state.state not in (STATE_ON, STATE_OFF):
                return None
            return (state.state == STATE_ON) != options[CONF_INVERTED]
        value = self._number(options[CONF_GRID_ENTITY])
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if value is not None and unit in PowerConverter.VALID_UNITS:
            value = PowerConverter.convert(value, unit, UnitOfPower.WATT)
        return None if value is None else value >= options[CONF_THRESHOLD]

    @callback
    def _grid_changed(self, event: Event[EventStateChangedData]) -> None:
        self._evaluate()

    @callback
    def _cancel_pending(self) -> None:
        if self._pending:
            self._pending()
            self._pending = None

    @callback
    def _evaluate(self) -> None:
        """Start or drop the waiting time before a change is believed."""
        grid = self._read_grid()
        if grid is None or grid is (self.outage is None):
            self._cancel_pending()
            if grid is not None and self.grid != grid:
                self.grid = grid
                self._update()
            return
        if self._pending:
            return
        since = dt_util.utcnow()

        @callback
        def confirmed(_now: datetime) -> None:
            self._pending = None
            self.grid = grid
            if grid:
                self._end_outage(since)
            else:
                self._begin_outage(since)

        delay = self.options[CONF_RETURN_DELAY if grid else CONF_OUTAGE_DELAY]
        if delay:
            self._pending = async_call_later(self.hass, delay, confirmed)
        else:
            confirmed(since)

    # --- outage ---------------------------------------------------------------

    @callback
    def _begin_outage(self, since: datetime) -> None:
        if self.test_until:
            self._finish_test(quiet=True)
        self._read_batteries()
        self._average.clear()
        self._sample(dt_util.utcnow())
        soc = self.soc
        self.outage = {
            "start": since.isoformat(),
            "seen": dt_util.utcnow().isoformat(),
            "start_soc": soc,
            "min_soc": soc,
            "start_wh": self._sum("stored"),
            "used": 0.0,
            "warned": [],
            "fridge": False,
            "critical": False,
            "gap": False,
            "expected": None,
            # devices still waiting from the previous outage stay on the list
            "changed": self.restore,
            "shed": [],
            "planned": any(w.covers(since, MARGIN) for w in self.windows),
        }
        self.restore = {}
        shed = self._find_shed()
        self.outage["shed"] = shed
        for entity_id in shed:
            state = self.hass.states.get(entity_id)
            self.outage["changed"][entity_id] = dict(state.as_dict())

        text = self.texts
        lines = [text("outage", time=text.clock(since)), self._battery_line()]
        if window := self._current_window():
            self.outage["expected"] = window.end.isoformat()
            lines.append(text("expected", time=text.clock(window.end)))
        if shed:
            lines.append(text("shedding", names=self._names(shed)))
        self._fire(MSG_OUTAGE, {"start": self.outage["start"], "soc": soc})
        self._start_task(self._async_shed(shed), "shed")
        self._send(MSG_OUTAGE, text("outage_title"), lines)
        self._update()

    def _find_shed(self) -> list[str]:
        """Devices from the list that are on now."""
        return [
            entity_id
            for entity_id in self.options[CONF_SHED]
            if (state := self.hass.states.get(entity_id))
            and state.state not in (*_MISSING, STATE_OFF)
        ]

    async def _async_shed(self, entity_ids: list[str]) -> None:
        async with self._lock:
            # first on disk: Home Assistant may lose power as well
            await self._store.async_save(self._data())
            await asyncio.gather(*(self._async_turn_off(item) for item in entity_ids))

    async def _async_turn_off(self, entity_id: str) -> None:
        try:
            async with asyncio.timeout(SERVICE_TIMEOUT):
                await self.hass.services.async_call(
                    entity_id.partition(".")[0],
                    "turn_off",
                    {"entity_id": entity_id},
                    blocking=True,
                    context=self._context,
                )
        except Exception as err:  # noqa: BLE001 - one broken device must not stop the rest
            _LOGGER.warning("Cannot switch off %s: %s", entity_id, err)
            if self.outage:
                self.outage["changed"].pop(entity_id, None)

    @callback
    def _shed_changed(self, event: Event[EventStateChangedData]) -> None:
        """Respect a device that somebody switched back on, and late devices."""
        entity_id = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state in _MISSING:
            return
        if (
            self.outage
            and entity_id in self.outage["changed"]
            and old is not None
            and old.state == STATE_OFF
            and new.state != STATE_OFF
        ):
            del self.outage["changed"][entity_id]
            self._save()
            self._update()
        elif not self.outage and entity_id in self.restore:
            self._start_task(self._async_restore(), "restore")

    async def _async_restore(self) -> None:
        """Switch back on what this integration switched off."""
        async with self._lock:
            for entity_id, saved in list(self.restore.items()):
                state = self.hass.states.get(entity_id)
                if state is None or state.state in _MISSING:
                    continue  # comes back later
                self.restore.pop(entity_id, None)
                before = State.from_dict(saved)
                if state.state != STATE_OFF or before is None:
                    continue
                try:
                    async with asyncio.timeout(SERVICE_TIMEOUT):
                        await async_reproduce_state(
                            self.hass, before, context=self._context
                        )
                except Exception as err:  # noqa: BLE001 - same as above
                    _LOGGER.warning("Cannot switch %s back on: %s", entity_id, err)
        self._save()
        self._update()

    @callback
    def _end_outage(self, since: datetime) -> None:
        outage, self.outage = self.outage, None
        self._read_batteries()
        soc = self.soc
        start = _time(outage["start"])
        since = max(since, start)
        minutes = (since - start).total_seconds() / 60
        start_soc = outage["start_soc"]
        if self.has_power_sensors:
            used = outage["used"]
        elif (
            outage["start_wh"] is not None and (now := self._sum("stored")) is not None
        ):
            used = max(0.0, outage["start_wh"] - now)
        else:
            used = None
        lowest = min(
            (v for v in (outage["min_soc"], soc) if v is not None), default=None
        )
        report = {
            "start": outage["start"],
            "end": since.isoformat(),
            "minutes": round(minutes),
            "used_wh": None if used is None else round(used),
            "used_percent": None
            if start_soc is None or soc is None
            else round(max(0, start_soc - soc)),
            "lowest": None if lowest is None else round(lowest),
            "planned": outage["planned"],
            "approximate": outage["gap"],
            "shed": [self.name(entity_id) for entity_id in outage["shed"]],
        }
        self.history = [report, *self.history][:HISTORY]
        self.restore |= outage["changed"]
        self._restore_until = (dt_util.utcnow() + RESTORE_FOR).isoformat()

        text = self.texts
        lines = [
            text(
                "return_about" if outage["gap"] else "return",
                duration=duration(minutes),
            ),
            self._used_line(report),
        ]
        if self.restore:
            lines.append(text("restoring", names=self._names(self.restore)))
        self._fire(MSG_RETURN, report)
        if self.restore:
            self._start_task(self._async_restore(), "restore")
        self._send(MSG_RETURN, text("return_title"), lines)
        if self._after_due and outage["planned"]:
            self._undo_preparation()
        self._save()
        self._update()

    def _used_line(self, report: dict[str, Any]) -> str:
        if report["used_percent"] is None or report["lowest"] is None:
            return ""
        used = report["used_wh"]
        return self.texts(
            "used",
            percent=report["used_percent"],
            lowest=report["lowest"],
            energy=f" ({used / 1000:.2f} kWh)" if used else "",
        )

    def _battery_line(self, key: str = "battery") -> str:
        if self.soc is None:
            return ""
        if key == "battery" and (minutes := self.runtime) is not None:
            return self.texts(
                "battery_runtime", soc=round(self.soc), runtime=duration(minutes)
            )
        return self.texts(key, soc=round(self.soc))

    # --- every 30 seconds -----------------------------------------------------

    @callback
    def _sample(self, now: datetime) -> None:
        """Add the load to the average and to the energy used."""
        load = self._sum("power")
        if load is not None:
            self._average.add(now, load)
            if self.outage and self._last_tick:
                passed = (now - self._last_tick).total_seconds()
                if 0 < passed < 300:
                    self.outage["used"] += load * passed / 3600
        self._last_tick = now

    async def _async_tick(self, _now: datetime) -> None:
        now = dt_util.utcnow()
        self._read_batteries()
        self._sample(now)
        self._evaluate()
        if self.outage:
            self._watch_outage(now)
        if self.restore and not self.outage:
            until = _time(self._restore_until)
            if until and now > until:
                _LOGGER.info("Gave up waiting for %s", ", ".join(self.restore))
                self.restore = {}
                self._save()
        if self._queue and self._quiet_until() is None:
            queue, self._queue = self._queue, []
            self._save()
            if len(queue) == 1:
                title, message = queue[0]["title"], queue[0]["message"]
            else:
                title = self.texts("summary_title")
                message = "\n\n".join(
                    f"{self.texts.clock(_time(item['time']))} {item['title']}\n{item['message']}"
                    for item in queue
                )
            self._start_task(self._async_send(title, message), "notify")
        if self._next_announcements is None or now >= self._next_announcements:
            self._next_announcements = now + ANNOUNCEMENTS_EVERY
            await self._async_announcements()
        await self._async_after(now)
        self._update()

    @callback
    def _watch_outage(self, now: datetime) -> None:
        outage, options, text = self.outage, self.options, self.texts
        outage["seen"] = now.isoformat()
        self._save()
        soc = self.soc
        if soc is not None:
            if outage["start_soc"] is None:
                outage["start_soc"] = soc
                outage["start_wh"] = self._sum("stored")
            outage["min_soc"] = min(soc, outage["min_soc"] or 100)
            # charging from the sun: warn again when it drops the next time
            outage["warned"] = [t for t in outage["warned"] if soc < t + 5]
            levels = {options[CONF_WARN_FIRST], options[CONF_WARN_SECOND]} - {0}
            crossed = [t for t in levels if soc <= t and t not in outage["warned"]]
            critical = options[CONF_CRITICAL] and soc <= options[CONF_CRITICAL]
            if critical and not outage["critical"]:
                outage["critical"] = True
                outage["warned"] = list(levels)
                self._critical(soc)
            elif crossed:
                outage["warned"] += crossed
                self._fire(MSG_LOW, {"soc": round(soc), "runtime": self.runtime})
                self._send(
                    MSG_LOW, text("low_title", soc=round(soc)), self._low_lines()
                )
        hours = options[CONF_FRIDGE_HOURS]
        if hours and not outage["fridge"] and self.outage_minutes >= hours * 60:
            outage["fridge"] = True
            self._fire(MSG_FRIDGE)
            self._send(
                MSG_FRIDGE,
                text("fridge_title"),
                [text("fridge", duration=duration(self.outage_minutes))],
            )

    def _low_lines(self) -> list[str]:
        text = self.texts
        runtime = self.runtime
        lines = [
            text("low_unknown")
            if runtime is None
            else text("low", runtime=duration(runtime))
        ]
        essential = self._essential_devices()
        registry = er.async_get(self.hass)
        for item in self.consumers():
            known = registry.async_get(item["entity_id"])
            if known and known.device_id in essential:
                continue
            if item["saves"] and item["saves"] >= 5 and len(lines) < 4:
                lines.append(
                    text("advice", name=item["name"], minutes=duration(item["saves"]))
                )
        return lines

    def _essential_devices(self) -> set[str]:
        """Devices never named in the advice."""
        registry = er.async_get(self.hass)
        return {
            entity.device_id
            for entity_id in self.options[CONF_ESSENTIAL]
            if (entity := registry.async_get(entity_id)) and entity.device_id
        }

    @callback
    def _critical(self, soc: float) -> None:
        text, actions = self.texts, self.options[CONF_CRITICAL_ACTIONS]
        lines = [text("critical")]
        if actions:
            lines.append(text("critical_action"))
            self._start_task(self._async_critical(actions), "critical action")
        self._fire(MSG_CRITICAL, {"soc": round(soc)})
        self._send(MSG_CRITICAL, text("critical_title", soc=round(soc)), lines)

    async def _async_critical(self, actions: list[dict[str, Any]]) -> None:
        # the action may shut down this very machine, so save first
        await self._store.async_save(self._data())
        await self._async_run(actions, "critical battery")

    async def _async_run(self, actions: list[dict[str, Any]], name: str) -> None:
        """Run actions chosen in the settings."""
        try:
            sequence = await async_validate_actions_config(self.hass, actions)
            script = Script(self.hass, sequence, f"{self.entry.title}: {name}", DOMAIN)
            await script.async_run(context=Context())
        except Exception:  # an error in the action of the user
            _LOGGER.exception("The action for %s failed", name)

    # --- announced outages ----------------------------------------------------

    @callback
    def _announcement_changed(self, event: Event[EventStateChangedData]) -> None:
        self._next_announcements = None  # read again with the next tick

    def _current_window(self) -> OutageWindow | None:
        """Announcement with a known end that explains the current outage."""
        now = dt_util.utcnow()
        return next(
            (
                w
                for w in self.windows
                if w.end and w.end > now and w.covers(now, MARGIN)
            ),
            None,
        )

    async def _async_announcements(self) -> None:
        await self.announcements.async_refresh()
        now = dt_util.utcnow()
        self.windows = self.announcements.windows(now)
        text, options = self.texts, self.options

        if self.outage:
            window = self._current_window()
            if window and window.end.isoformat() != self.outage["expected"]:
                self.outage["expected"] = window.end.isoformat()
                when = text.clock(window.end)
                self._fire(MSG_EXPECTED, {"end": window.end.isoformat()})
                self._send(
                    MSG_EXPECTED,
                    text("expected_title", time=when),
                    [self._battery_line()],
                )

        warn = timedelta(hours=options[CONF_WARN_HOURS])
        prepare = timedelta(hours=options[CONF_PREPARE_HOURS])
        actions = options[CONF_PREPARE_ACTIONS]
        for window in self.windows:
            ahead = window.start - now
            preparing = (
                bool(actions)
                and timedelta() < ahead <= prepare
                and window.key not in self._prepared
            )
            if preparing:
                self._prepared.append(window.key)
                self._after_due = (
                    window.end or window.start + timedelta(hours=8)
                ).isoformat()
                self._start_task(self._async_run(actions, "preparing"), "prepare")
            when = text.window(window.start, window.end)
            battery = self._battery_line("now_battery")
            extra = [text("preparing")] if preparing else []
            if warn and ahead <= warn and window.key not in self._warned:
                self._warned.append(window.key)
                if self.outage and window.covers(now, MARGIN):
                    continue  # it is dark already
                self._fire(
                    MSG_PLANNED,
                    {
                        "start": window.start.isoformat(),
                        "end": window.end.isoformat() if window.end else None,
                        "summary": window.summary,
                    },
                )
                if ahead > timedelta():
                    title = text("planned_title", when=when)
                    lines = [window.summary, battery, *extra]
                else:
                    title = text("reported_title")
                    lines = [text("reported", when=when), window.summary, battery]
                before = window.start if ahead > timedelta() else None
                self._send(MSG_PLANNED, title, lines, before)
            elif preparing:
                lines = [text("prepare", when=when), battery, *extra]
                self._send(
                    MSG_PLANNED, text("prepare_title"), lines, before=window.start
                )
        self._tidy(now)
        self._save()

    def _tidy(self, now: datetime) -> None:
        """Forget old announcements, and finished reports without a start."""
        current = {window.key for window in self.windows}

        def keep(key: str) -> bool:
            if key in current:
                return True
            if start := _time(key):
                return start > now - timedelta(days=2)
            return bool(self.announcements.errors)

        self._warned = [key for key in self._warned if keep(key)]
        self._prepared = [key for key in self._prepared if keep(key)]

    @callback
    def _undo_preparation(self) -> None:
        """Do not wait for the announced end, unless another outage follows."""
        now = dt_util.utcnow()
        if not any(w.start > now and w.key in self._prepared for w in self.windows):
            self._after_due = now.isoformat()

    async def _async_after(self, now: datetime) -> None:
        """Undo the preparation when the announced outage is over."""
        due = _time(self._after_due)
        if due is None or self.outage or self.grid is False or now < due:
            return
        self._after_due = None
        self._save()
        if actions := self.options[CONF_AFTER_ACTIONS]:
            await self._async_run(actions, "after the outage")

    # --- notifications --------------------------------------------------------

    def _quiet_until(self) -> datetime | None:
        if not self.options[CONF_QUIET]:
            return None
        return quiet_until(
            dt_util.now(),
            time.fromisoformat(self.options[CONF_QUIET_START]),
            time.fromisoformat(self.options[CONF_QUIET_END]),
        )

    @callback
    def _send(
        self, kind: str, title: str, lines: list[str], before: datetime | None = None
    ) -> None:
        """Send now, or keep for the end of the quiet hours."""
        message = "\n".join(line for line in lines if line)
        until = self._quiet_until()
        # an outage that starts before anybody wakes up is worth a sound now
        soon = before and until and before < until + timedelta(hours=1)
        if until and kind not in self.options[CONF_QUIET_ALLOW] and not soon:
            now = dt_util.utcnow().isoformat()
            self._queue.append({"title": title, "message": message, "time": now})
            self._save()
            return
        self._start_task(self._async_send(title, message), "notify")

    async def _async_send(self, title: str, message: str) -> None:
        targets = self.options[CONF_TARGETS]
        if not targets:
            await self._async_notify(
                "persistent_notification",
                "create",
                {"title": title, "message": message},
            )
            return
        services = self.hass.services
        calls = []
        for target in targets:
            data: dict[str, Any] = {"title": title, "message": message}
            if services.has_service("notify", target.removeprefix("notify.")):
                if extra := self.options[CONF_EXTRA].get(target):
                    data["data"] = extra
                service = target.removeprefix("notify.")
            else:  # a notify entity
                data["entity_id"] = target
                service = "send_message"
            calls.append(self._async_notify("notify", service, data))
        await asyncio.gather(*calls)

    async def _async_notify(
        self, domain: str, service: str, data: dict[str, Any]
    ) -> None:
        try:
            async with asyncio.timeout(SERVICE_TIMEOUT):
                await self.hass.services.async_call(
                    domain, service, data, blocking=True
                )
        except Exception as err:  # noqa: BLE001 - the other targets still get it
            _LOGGER.warning("Cannot notify through %s.%s: %s", domain, service, err)

    # --- services -------------------------------------------------------------

    @callback
    def start_test(self, minutes: float) -> None:
        """Show how an outage looks, without touching any device."""
        if self.outage:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="outage_now"
            )
        if self.test_until:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="test_now"
            )
        self.test_until = dt_util.utcnow() + timedelta(minutes=minutes)

        @callback
        def over(_now: datetime) -> None:
            self._test_timer = None
            self._finish_test()

        self._test_timer = async_call_later(self.hass, minutes * 60, over)
        self._read_batteries()
        text = self.texts
        lines = [text("outage_test"), self._battery_line()]
        if shed := self._find_shed():
            lines.append(text("shedding_test", names=self._names(shed)))
        self._test_message(text("outage_title"), lines)
        if self.soc is not None:
            title = text("low_title", soc=round(self.soc))
            self._test_message(title, self._low_lines())
        self._fire(EVENT_TEST_STARTED)
        self._update()

    @callback
    def end_test(self) -> None:
        """End the test early."""
        if not self.test_until:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="no_test"
            )
        self._finish_test()

    @callback
    def _finish_test(self, quiet: bool = False) -> None:
        if self._test_timer:
            self._test_timer()
            self._test_timer = None
        self.test_until = None
        if not quiet:
            self._test_message(self.texts("return_title"), [])
        self._fire(EVENT_TEST_ENDED)
        self._update()

    @callback
    def _test_message(self, title: str, lines: list[str]) -> None:
        text = self.texts
        message = "\n".join(line for line in (*lines, text("test_note")) if line)
        self._start_task(self._async_send(text("test") + title, message), "notify")

    async def async_restore_now(self) -> None:
        """Switch the devices back on without waiting for the grid."""
        if self.outage:
            self.restore |= self.outage["changed"]
            self.outage["changed"] = {}
        if not self.restore:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="nothing_to_restore"
            )
        self._restore_until = (dt_util.utcnow() + RESTORE_FOR).isoformat()
        await self._async_restore()
