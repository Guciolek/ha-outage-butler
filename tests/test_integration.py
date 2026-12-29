"""The integration inside Home Assistant."""

from datetime import UTC, datetime, timedelta

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant.config_entries import ConfigEntryState, ConfigSubentryData
from homeassistant.core import SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.outage_butler.const import DOMAIN

NOW = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
GRID = "binary_sensor.grid"
OPTIONS = {
    "method": "binary",
    "grid_entity": GRID,
    "outage_delay": 10,
    "return_delay": 60,
    "targets": ["notify.phone"],
}
BATTERY = {
    "soc_entity": "sensor.soc",
    "capacity": 1000,
    "power_entities": ["sensor.power"],
    "discharge_negative": False,
    "reserve": 10,
    "efficiency": 100,
}


class Home:
    """Shortcuts for the tests."""

    def __init__(self, hass, freezer):
        self.hass = hass
        self.freezer = freezer
        self.sent = async_mock_service(hass, "notify", "phone")

    async def add(self, batteries=(BATTERY,), **options):
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            title="Home power",
            options={**OPTIONS, **options},
            subentries_data=[
                ConfigSubentryData(
                    data=data,
                    subentry_type="battery",
                    title=f"Battery {number}",
                    unique_id=None,
                )
                for number, data in enumerate(batteries, 1)
            ],
        )
        self.entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done()

    async def wait(self, seconds, step=30):
        """Let the time pass in steps, as in a real house."""
        while seconds > 0:
            self.freezer.tick(min(step, seconds))
            seconds -= step
            async_fire_time_changed(self.hass)
            await self.hass.async_block_till_done()

    async def set(self, entity_id, state, attributes=None):
        self.hass.states.async_set(entity_id, state, attributes)
        await self.hass.async_block_till_done()

    async def outage(self):
        await self.set(GRID, "off")
        await self.wait(11, 11)

    async def power_back(self):
        await self.set(GRID, "on")
        await self.wait(61, 61)

    def state(self, domain, key):
        entity_id = er.async_get(self.hass).async_get_entity_id(
            domain, DOMAIN, f"{self.entry.entry_id}_{key}"
        )
        return self.hass.states.get(entity_id)

    @property
    def is_outage(self):
        return self.state("binary_sensor", "outage").state

    @property
    def titles(self):
        return [call.data["title"] for call in self.sent]

    async def call(self, service, **data):
        await self.hass.services.async_call(DOMAIN, service, data, blocking=True)
        await self.hass.async_block_till_done()


@pytest.fixture
async def home(hass, freezer):
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(NOW)
    assert await async_setup_component(hass, "homeassistant", {})
    hass.states.async_set(GRID, "on")
    hass.states.async_set("sensor.soc", "80", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.power", "100", {"unit_of_measurement": "W"})
    return Home(hass, freezer)


async def add_switches(hass, *names):
    assert await async_setup_component(
        hass,
        "input_boolean",
        {"input_boolean": {name: {"initial": True} for name in names}},
    )


# --- detecting ----------------------------------------------------------------


async def test_short_blip_is_ignored(hass, home):
    await home.add()
    await home.set(GRID, "off")
    await home.wait(5, 5)
    await home.set(GRID, "on")
    await home.wait(60)
    assert home.is_outage == "off"
    assert home.sent == []


async def test_outage_and_return(hass, home):
    await home.add()
    await home.outage()
    assert home.is_outage == "on"
    assert home.state("sensor", "status").state == "outage"
    assert home.titles == ["Power outage"]
    # 800 Wh minus the 10% reserve at 100 W
    assert "Battery 80%, enough for about 7 h" in home.sent[0].data["message"]

    await home.wait(3600)
    await home.set("sensor.soc", "70")
    # power that comes back only for a moment does not end the outage
    await home.set(GRID, "on")
    await home.wait(30)
    await home.set(GRID, "off")
    await home.wait(60)
    assert home.is_outage == "on"

    await home.power_back()
    assert home.is_outage == "off"
    assert home.titles[-1] == "Power is back"
    message = home.sent[-1].data["message"]
    assert "The outage lasted 1 h 2 min." in message
    assert "Battery used: 10% (0.10 kWh), lowest level 70%." in message
    (report,) = home.state("sensor", "last_outage").attributes["history"]
    assert report["minutes"] == 62
    assert report["used_percent"] == 10
    assert report["approximate"] is False


@pytest.mark.parametrize(
    ("options", "on", "off"),
    [
        ({"method": "sensor", "threshold": 5}, "120", "0"),
        ({"method": "sensor", "threshold": 100}, "231", "0"),
        ({"method": "ups"}, "OL CHRG", "OB DISCHRG"),
        ({"inverted": True}, "off", "on"),
    ],
)
async def test_other_ways_to_see_the_grid(hass, home, options, on, off):
    await home.set(GRID, on)
    await home.add(**options)
    await home.wait(60)
    assert home.is_outage == "off"
    await home.set(GRID, off)
    await home.wait(11, 11)
    assert home.is_outage == "on"
    await home.set(GRID, on)
    await home.wait(61, 61)
    assert home.is_outage == "off"


async def test_lost_connection_is_not_an_outage(hass, home):
    await home.add()
    await home.set(GRID, "unavailable")
    await home.wait(600)
    assert home.is_outage == "off"
    assert home.state("sensor", "status").attributes["grid_readable"] is False
    await home.outage()
    await home.set(GRID, "unknown")
    await home.wait(600)
    assert home.is_outage == "on"


async def test_silent_plug_can_mean_an_outage(hass, home):
    await home.set(GRID, "unavailable")
    await home.add(unavailable_is_outage=True)
    await home.wait(60)
    # not seen yet, for example right after the start of Home Assistant
    assert home.is_outage == "unknown"
    await home.set(GRID, "on")
    await home.set(GRID, "unavailable")
    await home.wait(60)
    assert home.is_outage == "on"


# --- battery ------------------------------------------------------------------


async def test_several_batteries(hass, home):
    hass.states.async_set("sensor.soc2", "20", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.energy2", "0.6", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.power2", "-0.2", {"unit_of_measurement": "kW"})
    second = {
        "soc_entity": "sensor.soc2",
        "energy_entity": "sensor.energy2",
        "power_entities": ["sensor.power2"],
        "discharge_negative": True,
        "reserve": 10,
        "efficiency": 50,
    }
    await home.add(batteries=(BATTERY, second))
    # 1000 Wh at 80% and 3000 Wh at 20%
    assert home.state("sensor", "battery").state == "35"
    assert home.state("sensor", "load").state == "300"
    # 700 Wh + half of 300 Wh at 300 W
    assert home.state("sensor", "runtime").state == "170"


async def test_ups_without_power_sensor(hass, home):
    battery = {key: value for key, value in BATTERY.items() if key != "power_entities"}
    await home.add(batteries=(battery,))
    await home.outage()
    assert home.state("sensor", "runtime").state == "unknown"
    await home.wait(1800)
    await home.set("sensor.soc", "75")
    await home.wait(30)
    # 50 Wh in half an hour, 650 Wh left
    assert 385 <= int(home.state("sensor", "runtime").state) <= 400
    assert home.state("sensor", "energy_used").state == "50"


async def test_warnings_with_advice(hass, home):
    ran = async_mock_service(hass, "script", "shutdown")
    hass.states.async_set(
        "sensor.tv", "50", {"unit_of_measurement": "W", "friendly_name": "TV"}
    )
    await home.add(
        consumers=["sensor.tv"],
        critical=12,
        critical_actions=[{"action": "script.shutdown"}],
    )
    await home.outage()
    await home.set("sensor.soc", "20")
    await home.wait(60)
    assert home.titles == ["Power outage", "Battery at 20%"]
    message = home.sent[-1].data["message"]
    assert "Enough for about 1 h." in message
    assert "Switching off TV gives about 1 h more." in message

    await home.set("sensor.soc", "12")
    await home.wait(60)
    assert home.titles[-1] == "Battery almost empty: 12%"
    assert len(ran) == 1
    await home.set("sensor.soc", "9")
    await home.wait(120)
    assert len(ran) == 1
    assert len(home.sent) == 3


async def test_fridge_reminder(hass, home):
    await home.add(fridge_hours=1)
    await home.outage()
    await home.wait(3500)
    assert home.titles == ["Power outage"]
    await home.wait(180)
    assert home.titles == ["Power outage", "Remember the fridge"]


# --- switching off and back on ------------------------------------------------


async def test_restores_only_what_it_changed(hass, home):
    await add_switches(hass, "heater", "pump", "lamp", "fan")
    await hass.services.async_call(
        "input_boolean", "turn_off", {"entity_id": "input_boolean.lamp"}, blocking=True
    )
    names = ("heater", "pump", "lamp")
    await home.add(shed=[f"input_boolean.{name}" for name in names])
    await home.outage()
    assert "Switching off: heater, pump." in home.sent[0].data["message"]
    assert hass.states.get("input_boolean.heater").state == "off"
    assert hass.states.get("input_boolean.pump").state == "off"
    assert hass.states.get("input_boolean.fan").state == "on"

    # somebody needs the pump, uses it and switches it off
    for service in ("turn_on", "turn_off"):
        await hass.services.async_call(
            "input_boolean", service, {"entity_id": "input_boolean.pump"}, blocking=True
        )
        await hass.async_block_till_done()

    await home.power_back()
    assert hass.states.get("input_boolean.heater").state == "on"
    assert hass.states.get("input_boolean.pump").state == "off"
    assert hass.states.get("input_boolean.lamp").state == "off"
    assert "Switching back on: heater." in home.sent[-1].data["message"]


async def test_nothing_is_switched_by_default(hass, home):
    await add_switches(hass, "heater")
    await home.add()
    await home.outage()
    assert hass.states.get("input_boolean.heater").state == "on"


async def test_device_that_comes_back_late(hass, home):
    on = async_mock_service(hass, "switch", "turn_on")
    off = async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set("switch.plug", "on")
    await home.add(shed=["switch.plug"])
    await home.outage()
    assert len(off) == 1
    await home.set("switch.plug", "unavailable")
    await home.power_back()
    assert on == []
    await home.set("switch.plug", "off")
    assert len(on) == 1


async def test_restore_now(hass, home):
    await add_switches(hass, "heater")
    await home.add(shed=["input_boolean.heater"])
    with pytest.raises(ServiceValidationError):
        await home.call("restore_now")
    await home.outage()
    await home.call("restore_now")
    assert hass.states.get("input_boolean.heater").state == "on"
    assert home.is_outage == "on"


async def test_continues_after_restart(hass, home):
    await add_switches(hass, "heater")
    await home.add(shed=["input_boolean.heater"])
    await home.outage()
    assert await hass.config_entries.async_unload(home.entry.entry_id)
    # Home Assistant had no power for two hours and the grid is back already
    home.freezer.tick(7200)
    hass.states.async_set(GRID, "on")
    assert await hass.config_entries.async_setup(home.entry.entry_id)
    await hass.async_block_till_done()
    assert home.is_outage == "on"
    assert len(home.sent) == 1
    await home.wait(61, 61)
    assert home.is_outage == "off"
    assert hass.states.get("input_boolean.heater").state == "on"
    assert "about 2 h" in home.sent[-1].data["message"]


async def test_history_keeps_twenty(hass, home):
    await home.add()
    for _ in range(22):
        await home.outage()
        await home.power_back()
    assert len(home.state("sensor", "last_outage").attributes["history"]) == 20


# --- test mode ----------------------------------------------------------------


async def test_test_mode_changes_nothing(hass, home):
    await add_switches(hass, "heater")
    ran = async_mock_service(hass, "script", "shutdown")
    await home.set("sensor.soc", "3")
    await home.add(
        shed=["input_boolean.heater"], critical_actions=[{"action": "script.shutdown"}]
    )
    await home.call("start_test", minutes=1)
    assert home.state("sensor", "status").state == "test"
    assert home.is_outage == "off"
    assert hass.states.get("input_boolean.heater").state == "on"
    assert all(title.startswith("TEST: ") for title in home.titles)
    assert "would switch off: heater" in home.sent[0].data["message"]
    with pytest.raises(ServiceValidationError):
        await home.call("start_test")
    await home.wait(90)
    assert home.state("sensor", "status").state == "grid"
    assert home.titles[-1] == "TEST: Power is back"
    assert ran == []
    assert home.state("sensor", "last_outage").attributes["history"] == []


async def test_real_outage_ends_the_test(hass, home):
    await home.add()
    await home.call("start_test")
    await home.outage()
    assert home.state("sensor", "status").state == "outage"
    assert home.titles[-1] == "Power outage"
    with pytest.raises(ServiceValidationError):
        await home.call("start_test")


# --- announced outages --------------------------------------------------------


def calendar(hass, events):
    async def get_events(call):
        return {"calendar.grid": {"events": events}}

    hass.states.async_set("calendar.grid", "off")
    hass.services.async_register(
        "calendar", "get_events", get_events, supports_response=SupportsResponse.ONLY
    )


def event(start, end, summary="Maintenance"):
    return {"start": start.isoformat(), "end": end.isoformat(), "summary": summary}


async def test_warns_and_prepares_before_planned_outage(hass, home):
    prepare = async_mock_service(hass, "script", "charge")
    after = async_mock_service(hass, "script", "usual")
    start = NOW + timedelta(hours=14)
    events = [event(start, start + timedelta(hours=2))]
    calendar(hass, events)
    await home.add(
        sources=["calendar.grid"],
        warn_hours=12,
        prepare_hours=6,
        prepare_actions=[{"action": "script.charge"}],
        after_actions=[{"action": "script.usual"}],
    )
    await home.wait(3600, 300)
    assert home.sent == []
    assert home.state("sensor", "next_announced").state == start.isoformat()

    await home.wait(4200, 300)
    assert home.titles == ["Power outage planned tomorrow 02:00–04:00"]
    assert prepare == []
    await home.wait(6 * 3600, 300)
    assert len(prepare) == 1
    assert home.titles[1:] == ["Preparing for the power outage"]

    # the outage comes, ends early, and the preparation is undone once
    home.freezer.move_to(start)
    await home.outage()
    assert "Expected back at 04:00." in home.sent[-1].data["message"]
    assert after == []
    events[0]["end"] = (start + timedelta(hours=3)).isoformat()
    await home.wait(600)
    assert home.titles[-1] == "Power expected back at 05:00"
    await home.power_back()
    await home.wait(60)
    assert len(after) == 1
    assert home.state("sensor", "last_outage").attributes["history"][0]["planned"]
    await home.wait(4 * 3600, 300)
    assert (len(prepare), len(after)) == (1, 1)


async def test_announcement_is_not_repeated_after_restart(hass, home):
    start = NOW + timedelta(hours=3)
    calendar(hass, [event(start, start + timedelta(hours=2))])
    await home.add(sources=["calendar.grid"])
    await home.wait(60)
    assert len(home.sent) == 1
    assert await hass.config_entries.async_reload(home.entry.entry_id)
    await home.wait(600)
    assert len(home.sent) == 1


async def test_filter_and_all_day_events(hass, home):
    start = NOW + timedelta(hours=3)
    end = start + timedelta(hours=2)
    calendar(
        hass,
        [
            event(start, end, "Dentist"),
            {"start": "2027-01-15", "end": "2027-01-16", "summary": "Power: remark"},
            event(start + timedelta(hours=3), end + timedelta(hours=3), "No POWER"),
        ],
    )
    await home.add(sources=["calendar.grid"], filter="power, prąd")
    await home.wait(60)
    assert home.titles == ["Power outage planned today 18:00–20:00"]


async def test_sensor_of_another_integration(hass, home):
    start = NOW + timedelta(hours=3)
    await home.add(sources=["sensor.operator"])
    await home.wait(60)
    assert home.state("sensor", "status").attributes["announcement_errors"]
    await home.set("sensor.operator", start.isoformat(), {"device_class": "timestamp"})
    await home.wait(60)
    assert home.titles == ["Power outage planned today 15:00"]


# --- notifications ------------------------------------------------------------


async def test_quiet_hours_collect_messages(hass, home):
    home.freezer.move_to(NOW.replace(hour=23))
    await home.add(quiet=True, quiet_allow=["outage_started"])
    await home.outage()
    await home.wait(300)
    await home.power_back()
    assert home.titles == ["Power outage"]
    home.freezer.move_to(NOW.replace(day=16, hour=7, minute=1))
    await home.wait(60)
    assert home.titles == ["Power outage", "Power is back"]


async def test_planned_outage_before_the_morning_is_not_held(hass, home):
    home.freezer.move_to(NOW.replace(hour=23))
    start = NOW.replace(day=16, hour=6)
    calendar(hass, [event(start, start + timedelta(hours=2))])
    await home.add(sources=["calendar.grid"], quiet=True)
    await home.wait(60)
    assert len(home.sent) == 1


async def test_extra_data_and_broken_target(hass, home):
    other = async_mock_service(hass, "notify", "other")
    hass.services.async_register("notify", "broken", lambda call: 1 / 0)
    await home.add(
        targets=["notify.broken", "notify.phone", "notify.other"],
        extra={"notify.phone": {"priority": "high"}},
    )
    await home.outage()
    assert home.sent[0].data["data"] == {"priority": "high"}
    assert "data" not in other[0].data


async def test_without_target(hass, home):
    created = async_mock_service(hass, "persistent_notification", "create")
    await home.add(targets=[])
    await home.outage()
    assert created[0].data["title"] == "Power outage"


async def test_polish(hass, home):
    hass.config.language = "pl"
    await home.add()
    await home.outage()
    assert home.titles == ["Brak prądu"]
    assert "wystarczy na około 7 h" in home.sent[0].data["message"]


# --- setup --------------------------------------------------------------------


async def test_setup_in_the_user_interface(hass, home):
    flows = hass.config_entries.flow
    result = await flows.async_init(DOMAIN, context={"source": "user"})
    result = await flows.async_configure(
        result["flow_id"], {"name": "Home power", "method": "binary"}
    )
    assert result["step_id"] == "grid_binary"
    result = await flows.async_configure(result["flow_id"], {"grid_entity": GRID})
    assert result["step_id"] == "battery"
    battery = {"name": "Station", "soc_entity": "sensor.soc"}
    result = await flows.async_configure(result["flow_id"], battery)
    assert result["errors"] == {"base": "no_capacity"}
    result = await flows.async_configure(
        result["flow_id"], {**battery, "capacity": 1000}
    )
    assert result["step_id"] == "devices"
    result = await flows.async_configure(result["flow_id"], {})
    assert result["step_id"] == "notify"
    result = await flows.async_configure(
        result["flow_id"], {"targets": ["notify.phone"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.options["shed"] == []

    # a second battery, then a change of it
    subentries = hass.config_entries.subentries
    result = await subentries.async_init(
        (entry.entry_id, "battery"), context={"source": "user"}
    )
    result = await subentries.async_configure(
        result["flow_id"], {**battery, "name": "Second", "capacity": 2000}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(entry.runtime_data.batteries) == 2


async def test_options(hass, home):
    await home.add(filter="old")
    options = hass.config_entries.options

    async def open_form(step):
        result = await options.async_init(home.entry.entry_id)
        assert result["type"] is FlowResultType.MENU
        # HACS rule: no promotional links in config or options dialogs.
        assert not result.get("description_placeholders")
        return await options.async_configure(result["flow_id"], {"next_step_id": step})

    result = await open_form("announced")
    result = await options.async_configure(
        result["flow_id"],
        {"sources": ["calendar.grid"], "prepare_actions": [{"action": "script.x"}]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "filter" not in home.entry.options
    assert home.entry.options["grid_entity"] == GRID

    result = await open_form("notify_extra")
    result = await options.async_configure(
        result["flow_id"], {"notify.phone": {"priority": "high"}}
    )
    assert home.entry.options["extra"] == {"notify.phone": {"priority": "high"}}

    result = await open_form("grid")
    result = await options.async_configure(result["flow_id"], {"method": "ups"})
    assert result["step_id"] == "grid_ups"
    result = await options.async_configure(
        result["flow_id"], {"grid_entity": "sensor.ups"}
    )
    assert home.entry.options["method"] == "ups"
    await hass.async_block_till_done()


async def test_diagnostics_and_removal(hass, home):
    from custom_components.outage_butler.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    await home.add(ics_url=None)
    data = await async_get_config_entry_diagnostics(hass, home.entry)
    assert "notify.phone" not in str(data)
    assert await hass.config_entries.async_remove(home.entry.entry_id)
