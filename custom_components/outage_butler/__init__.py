"""Outage Butler: looks after the house when the power goes out."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .controller import OutageButlerConfigEntry, OutageController
from .http import async_register_frontend

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]

ATTR_ENTRY = "config_entry"
ATTR_MINUTES = "minutes"
_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTRY): cv.string})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""

    def controller(call: ServiceCall) -> OutageController:
        entries = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
            and call.data.get(ATTR_ENTRY, entry.entry_id) == entry.entry_id
        ]
        if len(entries) != 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="choose_entry"
            )
        return entries[0].runtime_data

    async def start_test(call: ServiceCall) -> None:
        controller(call).start_test(call.data[ATTR_MINUTES])

    async def end_test(call: ServiceCall) -> None:
        controller(call).end_test()

    async def restore_now(call: ServiceCall) -> None:
        await controller(call).async_restore_now()

    hass.services.async_register(
        DOMAIN,
        "start_test",
        start_test,
        _SCHEMA.extend(
            {
                vol.Optional(ATTR_MINUTES, default=5): vol.All(
                    vol.Coerce(float), vol.Range(min=1, max=60)
                )
            }
        ),
    )
    hass.services.async_register(DOMAIN, "end_test", end_test, _SCHEMA)
    hass.services.async_register(DOMAIN, "restore_now", restore_now, _SCHEMA)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: OutageButlerConfigEntry
) -> bool:
    """Set up one group of batteries."""
    version = str((await async_get_integration(hass, DOMAIN)).version)
    await async_register_frontend(hass, version)
    controller = entry.runtime_data = OutageController(hass, entry, version)
    # before anything slow, so a change made during the setup is not missed
    entry.async_on_unload(entry.add_update_listener(_async_changed))
    await controller.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_changed(hass: HomeAssistant, entry: OutageButlerConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: OutageButlerConfigEntry
) -> bool:
    """Unload the entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(
    hass: HomeAssistant, entry: OutageButlerConfigEntry
) -> None:
    """Remove the stored history."""
    await OutageController(hass, entry, "").async_forget()
