"""Events for automations."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_TEST_ENDED, EVENT_TEST_STARTED, MESSAGES
from .controller import OutageButlerConfigEntry
from .entity import OutageButlerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OutageButlerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the entity."""
    async_add_entities([OutageEvent(entry, "events")])


class OutageEvent(OutageButlerEntity, EventEntity):
    """Everything that happens, one event each."""

    _attr_event_types = [*MESSAGES, EVENT_TEST_STARTED, EVENT_TEST_ENDED]

    async def async_added_to_hass(self) -> None:
        """Follow events only, not every update."""
        self.async_on_remove(self.controller.async_add_event_listener(self._happened))

    @callback
    def _happened(self, kind: str, data: dict[str, Any]) -> None:
        self._trigger_event(kind, data)
        self.async_write_ha_state()
