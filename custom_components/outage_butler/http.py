"""Serves the dashboard card."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, URL_BASE


async def async_register_frontend(hass: HomeAssistant, version: str) -> None:
    """Register the card once per Home Assistant start."""
    if hass.data.get(DOMAIN):
        return
    hass.data[DOMAIN] = True
    folder = str(Path(__file__).parent / "frontend")
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"{URL_BASE}/frontend", folder, True)]
    )
    add_extra_js_url(hass, f"{URL_BASE}/frontend/outage-butler-card.js?v={version}")
