"""Setup and options, all in the user interface."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.script import async_validate_actions_config
from homeassistant.helpers.selector import (
    ActionSelector,
    BooleanSelector,
    EntityFilterSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
from homeassistant.util import dt as dt_util

from .announcements import SourceError, async_get_ics, read_ics
from .const import (
    CONF_AFTER_ACTIONS,
    CONF_ALL_DAY,
    CONF_CAPACITY,
    CONF_CONSUMERS,
    CONF_CRITICAL,
    CONF_CRITICAL_ACTIONS,
    CONF_EFFICIENCY,
    CONF_ENERGY,
    CONF_ESSENTIAL,
    CONF_EXTRA,
    CONF_FILTER,
    CONF_FRIDGE_HOURS,
    CONF_GRID_ENTITY,
    CONF_ICS,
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
    CONF_SOURCES,
    CONF_TARGETS,
    CONF_THRESHOLD,
    CONF_UNAVAILABLE,
    CONF_WARN_FIRST,
    CONF_WARN_HOURS,
    CONF_WARN_SECOND,
    DEFAULTS,
    DOMAIN,
    DONATE_LINKS,
    MESSAGES,
    METHOD_BINARY,
    METHOD_SENSOR,
    METHOD_UPS,
    METHODS,
    SUBENTRY_BATTERY,
)

SHED_DOMAINS = [
    "climate",
    "fan",
    "humidifier",
    "input_boolean",
    "light",
    "media_player",
    "switch",
]


def _entity(
    domain: str | list[str],
    device_class: list[str] | None = None,
    multiple: bool = False,
) -> EntitySelector:
    rule = EntityFilterSelectorConfig(domain=domain)
    if device_class:
        rule["device_class"] = device_class
    return EntitySelector(EntitySelectorConfig(filter=[rule], multiple=multiple))


def _number(
    low: float, high: float, unit: str | None = None, step: float = 1
) -> NumberSelector:
    config = NumberSelectorConfig(
        min=low, max=high, step=step, mode=NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _with_default(key: str) -> vol.Required:
    return vol.Required(key, default=DEFAULTS[key])


METHOD_FIELD = {
    vol.Required(CONF_METHOD, default=METHOD_BINARY): SelectSelector(
        SelectSelectorConfig(
            options=list(METHODS),
            translation_key=CONF_METHOD,
            mode=SelectSelectorMode.LIST,
        )
    )
}
UNAVAILABLE = {_with_default(CONF_UNAVAILABLE): BooleanSelector()}
DELAYS = {
    _with_default(CONF_OUTAGE_DELAY): _number(0, 600, "s"),
    _with_default(CONF_RETURN_DELAY): _number(0, 1800, "s"),
}
GRID_SCHEMAS = {
    METHOD_BINARY: vol.Schema(
        {
            vol.Required(CONF_GRID_ENTITY): _entity(
                ["binary_sensor", "input_boolean", "switch"]
            ),
            _with_default(CONF_INVERTED): BooleanSelector(),
            **UNAVAILABLE,
            **DELAYS,
        }
    ),
    METHOD_SENSOR: vol.Schema(
        {
            vol.Required(CONF_GRID_ENTITY): _entity(["sensor", "input_number"]),
            _with_default(CONF_THRESHOLD): _number(0.1, 10000, step=0.1),
            **UNAVAILABLE,
            **DELAYS,
        }
    ),
    METHOD_UPS: vol.Schema(
        {vol.Required(CONF_GRID_ENTITY): _entity("sensor"), **DELAYS}
    ),
}
BATTERY_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): TextSelector(),
        vol.Required(CONF_SOC): _entity(["sensor", "input_number"]),
        vol.Optional(CONF_CAPACITY): _number(1, 1_000_000, "Wh"),
        vol.Optional(CONF_ENERGY): _entity("sensor", ["energy", "energy_storage"]),
        vol.Optional(CONF_POWER, default=[]): _entity(
            "sensor", ["power"], multiple=True
        ),
        vol.Required(CONF_NEGATIVE, default=False): BooleanSelector(),
        vol.Required(CONF_RESERVE, default=10): _number(0, 90, "%"),
        vol.Required(CONF_EFFICIENCY, default=85): _number(10, 100, "%"),
    }
)
DEVICES_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_CONSUMERS, default=[]): _entity(
            "sensor", ["power"], multiple=True
        ),
        vol.Optional(CONF_ESSENTIAL, default=[]): EntitySelector(
            EntitySelectorConfig(multiple=True)
        ),
        vol.Optional(CONF_SHED, default=[]): _entity(SHED_DOMAINS, multiple=True),
    }
)
WARNINGS_SCHEMA = vol.Schema(
    {
        _with_default(CONF_WARN_FIRST): _number(0, 95, "%"),
        _with_default(CONF_WARN_SECOND): _number(0, 95, "%"),
        _with_default(CONF_CRITICAL): _number(0, 95, "%"),
        vol.Optional(CONF_CRITICAL_ACTIONS, default=[]): ActionSelector(),
        _with_default(CONF_FRIDGE_HOURS): _number(0, 48, "h", 0.5),
    }
)
ANNOUNCED_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_SOURCES, default=[]): _entity(
            ["binary_sensor", "calendar", "sensor"], multiple=True
        ),
        vol.Optional(CONF_ICS): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        ),
        vol.Optional(CONF_FILTER): TextSelector(),
        _with_default(CONF_ALL_DAY): BooleanSelector(),
        _with_default(CONF_WARN_HOURS): _number(0, 168, "h", 0.5),
        _with_default(CONF_PREPARE_HOURS): _number(0, 168, "h", 0.5),
        vol.Optional(CONF_PREPARE_ACTIONS, default=[]): ActionSelector(),
        vol.Optional(CONF_AFTER_ACTIONS, default=[]): ActionSelector(),
    }
)


def _notify_schema(hass: HomeAssistant) -> vol.Schema:
    targets = {
        f"notify.{service}"
        for service in hass.services.async_services_for_domain("notify")
        if service not in ("send_message", "persistent_notification")
    } | set(hass.states.async_entity_ids("notify"))
    return vol.Schema(
        {
            vol.Optional(CONF_TARGETS, default=[]): SelectSelector(
                SelectSelectorConfig(
                    options=sorted(targets),
                    multiple=True,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            _with_default(CONF_QUIET): BooleanSelector(),
            _with_default(CONF_QUIET_START): TimeSelector(),
            _with_default(CONF_QUIET_END): TimeSelector(),
            vol.Optional(
                CONF_QUIET_ALLOW, default=DEFAULTS[CONF_QUIET_ALLOW]
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(MESSAGES),
                    multiple=True,
                    translation_key="message",
                    mode=SelectSelectorMode.LIST,
                )
            ),
        }
    )


def _check_battery(user_input: dict[str, Any]) -> dict[str, str]:
    if user_input.get(CONF_CAPACITY) or user_input.get(CONF_ENERGY):
        return {}
    return {"base": "no_capacity"}


async def _check_actions(
    hass: HomeAssistant, user_input: dict[str, Any], *keys: str
) -> dict[str, str]:
    errors = {}
    for key in keys:
        try:
            await async_validate_actions_config(hass, user_input.get(key) or [])
        except (vol.Invalid, HomeAssistantError):
            errors[key] = "bad_action"
    return errors


class OutageButlerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Grid, first battery, devices, notifications."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._name = ""
        self._options: dict[str, Any] = {}
        self._battery: list[ConfigSubentryData] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return OutageButlerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """More batteries are added with a button."""
        return {SUBENTRY_BATTERY: BatteryFlow}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a name and how the grid is watched."""
        if user_input is not None:
            self._name = user_input[CONF_NAME]
            method = self._options[CONF_METHOD] = user_input[CONF_METHOD]
            return await getattr(self, f"async_step_grid_{method}")()
        polish = self.hass.config.language.startswith("pl")
        name = "Zasilanie domu" if polish else "Home power"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_NAME, default=name): TextSelector(), **METHOD_FIELD}
            ),
        )

    async def _async_grid(
        self, method: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id=f"grid_{method}", data_schema=GRID_SCHEMAS[method]
            )
        self._options |= user_input
        return await self.async_step_battery()

    async def async_step_grid_binary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """On/off entity."""
        return await self._async_grid(METHOD_BINARY, user_input)

    async def async_step_grid_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Power or voltage at the input."""
        return await self._async_grid(METHOD_SENSOR, user_input)

    async def async_step_grid_ups(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Status of a UPS."""
        return await self._async_grid(METHOD_UPS, user_input)

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the first battery."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_battery(user_input)):
            data = dict(user_input)
            self._battery = [
                ConfigSubentryData(
                    title=data.pop(CONF_NAME),
                    data=data,
                    subentry_type=SUBENTRY_BATTERY,
                    unique_id=None,
                )
            ]
            return await self.async_step_devices()
        return self.async_show_form(
            step_id="battery",
            data_schema=self.add_suggested_values_to_schema(BATTERY_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for devices, all optional."""
        if user_input is None:
            return self.async_show_form(step_id="devices", data_schema=DEVICES_SCHEMA)
        self._options |= user_input
        return await self.async_step_notify()

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask who to tell."""
        if user_input is None:
            return self.async_show_form(
                step_id="notify", data_schema=_notify_schema(self.hass)
            )
        return self.async_create_entry(
            title=self._name,
            data={},
            options=self._options | user_input,
            subentries=self._battery,
        )


class BatteryFlow(ConfigSubentryFlow):
    """Add or change a battery."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a battery."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_battery(user_input)):
            data = dict(user_input)
            return self.async_create_entry(title=data.pop(CONF_NAME), data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(BATTERY_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a battery."""
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_battery(user_input)):
            data = dict(user_input)
            return self.async_update_and_abort(
                self._get_entry(), subentry, title=data.pop(CONF_NAME), data=data
            )
        shown = user_input or {CONF_NAME: subentry.title, **subentry.data}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(BATTERY_SCHEMA, shown),
            errors=errors,
        )


class OutageButlerOptionsFlow(OptionsFlow):
    """Menu with small forms."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the menu."""
        menu = ["announced", "warnings", "devices", "notify", "notify_extra", "grid"]
        if not self.config_entry.options.get(CONF_TARGETS):
            menu.remove("notify_extra")
        return self.async_show_menu(
            step_id="init",
            menu_options=menu,
            description_placeholders={"links": DONATE_LINKS},
        )

    @callback
    def _form(
        self,
        step_id: str,
        schema: vol.Schema,
        user_input: dict[str, Any] | None = None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or self.config_entry.options
            ),
            errors=errors,
        )

    @callback
    def _save(self, schema: vol.Schema, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Save one form. A field left empty is removed, not kept."""
        fields = {str(key) for key in schema.schema}
        kept = {k: v for k, v in self.config_entry.options.items() if k not in fields}
        return self.async_create_entry(data=kept | user_input)

    async def async_step_grid(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how the grid is watched."""
        if user_input is None:
            return self._form("grid", vol.Schema(METHOD_FIELD))
        return await getattr(self, f"async_step_grid_{user_input[CONF_METHOD]}")()

    async def _async_grid(
        self, method: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._form(f"grid_{method}", GRID_SCHEMAS[method])
        return self._save(GRID_SCHEMAS[method], user_input | {CONF_METHOD: method})

    async def async_step_grid_binary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """On/off entity."""
        return await self._async_grid(METHOD_BINARY, user_input)

    async def async_step_grid_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Power or voltage at the input."""
        return await self._async_grid(METHOD_SENSOR, user_input)

    async def async_step_grid_ups(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Status of a UPS."""
        return await self._async_grid(METHOD_UPS, user_input)

    async def async_step_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Devices."""
        if user_input is None:
            return self._form("devices", DEVICES_SCHEMA)
        return self._save(DEVICES_SCHEMA, user_input)

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Notifications."""
        schema = _notify_schema(self.hass)
        if user_input is None:
            return self._form("notify", schema)
        return self._save(schema, user_input)

    async def async_step_notify_extra(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Extra data for each target. The target is the label of its field."""
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            extra = {key: value for key, value in user_input.items() if value}
            if all(isinstance(value, dict) for value in extra.values()):
                return self.async_create_entry(data={**options, CONF_EXTRA: extra})
            errors["base"] = "bad_extra"
        schema = vol.Schema(
            {vol.Optional(key): ObjectSelector() for key in options[CONF_TARGETS]}
        )
        return self.async_show_form(
            step_id="notify_extra",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or options.get(CONF_EXTRA, {})
            ),
            errors=errors,
        )

    async def async_step_warnings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Low battery and the fridge."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _check_actions(self.hass, user_input, CONF_CRITICAL_ACTIONS)
            if not errors:
                return self._save(WARNINGS_SCHEMA, user_input)
        return self._form("warnings", WARNINGS_SCHEMA, user_input, errors)

    async def async_step_announced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Announced outages."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _check_actions(
                self.hass, user_input, CONF_PREPARE_ACTIONS, CONF_AFTER_ACTIONS
            )
            if url := user_input.get(CONF_ICS):
                try:
                    text = await async_get_ics(self.hass, url)
                    await self.hass.async_add_executor_job(
                        read_ics, text, dt_util.utcnow(), True
                    )
                except SourceError:
                    errors[CONF_ICS] = "bad_ics"
            if not errors:
                return self._save(ANNOUNCED_SCHEMA, user_input)
        return self._form("announced", ANNOUNCED_SCHEMA, user_input, errors)
