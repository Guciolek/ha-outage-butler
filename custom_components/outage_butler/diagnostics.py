"""Diagnostics without names of people or addresses."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_EXTRA, CONF_FILTER, CONF_ICS, CONF_TARGETS
from .controller import OutageButlerConfigEntry

TO_REDACT = {CONF_EXTRA, CONF_FILTER, CONF_ICS, CONF_TARGETS, "summary"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OutageButlerConfigEntry
) -> dict[str, Any]:
    """Return diagnostics."""
    controller = entry.runtime_data
    return {
        "options": async_redact_data(dict(entry.options), TO_REDACT),
        "battery_settings": [dict(item.data) for item in entry.subentries.values()],
        "batteries": [asdict(item) for item in controller.batteries.values()],
        "status": controller.status,
        "outage": async_redact_data(controller.outage or {}, {"changed"}),
        "history": controller.history,
        "announced": [
            {"start": item.start, "end": item.end} for item in controller.windows
        ],
        "announcement_errors": controller.announcements.errors,
    }
