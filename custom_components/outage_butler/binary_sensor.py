"""Tells automations about a power outage."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controller import OutageButlerConfigEntry
from .entity import OutageButlerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OutageButlerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the entity."""
    async_add_entities([OutageSensor(entry, "outage")])


class OutageSensor(OutageButlerEntity, BinarySensorEntity):
    """On in a real outage. A test never turns it on, automations may listen."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        """Return true without the grid."""
        if self.controller.outage:
            return True
        return None if self.controller.grid is None else False
