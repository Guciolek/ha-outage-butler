"""Numbers about the batteries and the outage."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_ESSENTIAL, CONF_SHED
from .controller import OutageButlerConfigEntry, OutageController
from .entity import OutageButlerEntity

STATUSES = ["grid", "outage", "test", "no_data"]


def _round(value: float | None) -> int | None:
    return None if value is None else round(value)


def _status(controller: OutageController) -> dict[str, Any]:
    """Everything the dashboard card shows."""
    outage = controller.outage or {}
    changed = outage.get("changed") or controller.restore
    return {
        "config_entry": controller.entry.entry_id,
        "grid_readable": controller.grid_readable,
        "since": outage.get("start"),
        "expected_end": outage.get("expected"),
        "test_until": controller.test_until,
        "battery": _round(controller.soc),
        "runtime": controller.runtime,
        "load": _round(controller.load),
        "batteries": [
            {
                "name": battery.name,
                "level": _round(battery.soc),
                "power": _round(battery.power),
                "connected": battery.fresh,
            }
            for battery in controller.batteries.values()
        ],
        "consumers": controller.consumers()[:5],
        "switch_off": [
            {"entity_id": entity_id, "waiting": entity_id in changed}
            for entity_id in controller.options[CONF_SHED]
        ],
        "essential": controller.options[CONF_ESSENTIAL],
        "announced": [
            {"start": item.start, "end": item.end, "summary": item.summary}
            for item in controller.windows[:3]
        ],
        "announcement_errors": sorted(controller.announcements.errors),
    }


def _next(controller: OutageController) -> datetime | None:
    now = dt_util.utcnow()
    return next((w.start for w in controller.windows if w.start > now), None)


def _next_details(controller: OutageController) -> dict[str, Any]:
    now = dt_util.utcnow()
    window = next((w for w in controller.windows if w.start > now), None)
    return {"end": window.end, "summary": window.summary} if window else {}


def _last(controller: OutageController) -> datetime | None:
    if not controller.history:
        return None
    return dt_util.parse_datetime(controller.history[0]["start"])


def _top(controller: OutageController) -> str | None:
    found = controller.consumers()
    return found[0]["name"][:255] if found else None


@dataclass(frozen=True, kw_only=True)
class Description(SensorEntityDescription):
    """How to read a sensor from the controller."""

    value: Callable[[OutageController], Any]
    details: Callable[[OutageController], dict[str, Any]] | None = None


SENSORS = (
    Description(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUSES,
        value=lambda c: c.status,
        details=_status,
    ),
    Description(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda c: _round(c.soc),
    ),
    Description(
        key="runtime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda c: c.runtime,
    ),
    Description(
        key="load",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda c: _round(c.load),
    ),
    Description(
        key="outage_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda c: int(c.outage_minutes or 0),
    ),
    Description(
        key="energy_used",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value=lambda c: _round(c.used_wh) or 0,
    ),
    Description(
        key="top_consumer",
        value=_top,
        details=lambda c: {"consumers": c.consumers()},
    ),
    Description(
        key="next_announced",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_next,
        details=_next_details,
    ),
    Description(
        key="last_outage",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_last,
        details=lambda c: {"history": c.history},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OutageButlerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the entities."""
    async_add_entities(ButlerSensor(entry, item) for item in SENSORS)


class ButlerSensor(OutageButlerEntity, SensorEntity):
    """One number."""

    entity_description: Description
    # lists for the card change all the time and would only fill the database
    _unrecorded_attributes = frozenset(
        {
            "announced",
            "announcement_errors",
            "batteries",
            "consumers",
            "essential",
            "history",
            "switch_off",
        }
    )

    def __init__(self, entry: OutageButlerConfigEntry, item: Description) -> None:
        """Initialize."""
        super().__init__(entry, item.key)
        self.entity_description = item

    @property
    def native_value(self) -> Any:
        """Return the value."""
        return self.entity_description.value(self.controller)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the details."""
        details = self.entity_description.details
        return details(self.controller) if details else None
