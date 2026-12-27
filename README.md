<p align="center"><img src="custom_components/outage_butler/brand/icon@2x.png" width="140" alt="Outage Butler icon"></p>

# Outage Butler

**English** · [Polski](README.pl.md)

[![buycoffee.to](https://img.shields.io/badge/buycoffee.to-guciolek-ffbf00?logo=buymeacoffee&logoColor=black)](https://buycoffee.to/guciolek)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-guciolek-ffdd00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/guciolek)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

**Looks after your home when the power goes out. For Home Assistant and any battery: a power station, a home battery or a UPS.**

It tells you that the grid is gone and how long the battery will last, switches off what you chose, warns you in time and
puts everything back when the power returns. If your grid operator announces an outage, it can charge the battery first.
Everything is set up in the user interface, no YAML.

<p>
  <img src="docs/img/card-en.png" width="380" alt="The card with power from the grid">
  <img src="docs/img/card-outage-en.png" width="380" alt="The card in a power outage">
</p>

## Beta: not yet tested in a real outage

> [!WARNING]
> Outage Butler is new. It passes its automated tests and ran in a test Home Assistant, but **nobody has reported a real
> power outage with it yet**. Please do not rely on it alone, and use **Run a test** on the card first.
>
> Tell us how it went, good or bad: [report a problem](https://github.com/Guciolek/ha-outage-butler/issues/new?template=bug_report.yml) ·
> [my battery works](https://github.com/Guciolek/ha-outage-butler/issues/new?template=battery_works.yml) · [all issues](https://github.com/Guciolek/ha-outage-butler/issues).

**Tested with**

| What | Result |
|---|---|
| Automated tests with simulated batteries, on the oldest supported Home Assistant and a current one | pass |
| A test Home Assistant: setup, settings, card | works |
| Real power stations, home batteries and UPS devices | **no reports yet** |
| A real power outage | **no reports yet** |

This project is made with the help of AI: much of the code, tests and texts was written by an AI assistant.

## Features

- **Made for any battery with sensors in Home Assistant**, for example EcoFlow, Bluetti, Anker, Victron, Huawei, Deye, or a UPS
  through NUT or APC UPS Daemon. Several batteries count as one.
- **Honest time left**: from the average load of the last 10 minutes, without the part of the energy that the battery
  keeps in reserve and the inverter loses.
- **Advice**: "Switching off TV gives about 1 h more".
- **Switches off devices you choose** and back on afterwards. Only the ones it switched off itself, and not the ones
  somebody changed in the meantime. The list is empty at first.
- **Announced outages** from any calendar, sensor or iCal address: a warning hours ahead, and an action such as charging
  the battery from the grid.
- **Low battery warnings** and an action for the last moment, for example a safe shutdown of a server.
- **Report** after every outage and a history of the last 20.
- **Test button** that shows the notifications without switching anything off.
- **Survives a restart** of Home Assistant in the middle of an outage.
- Quiet hours, fridge reminder, English and Polish.

## Installation

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Guciolek&repository=ha-outage-butler&category=integration)

Requires Home Assistant 2025.4 or newer.

**Home Assistant 2026.11 or newer** (built-in Marketplace): **Settings → Marketplace → Add from link**.

**Older Home Assistant** with [HACS](https://hacs.xyz): **HACS → ⋮ → Custom repositories**, type **Integration**.

The address is `https://github.com/Guciolek/ha-outage-butler`. Install **Outage Butler** and restart Home Assistant.

**Without HACS**: copy `custom_components/outage_butler` to the `custom_components` folder of your configuration and
restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → Outage Butler.**

1. **How to tell that the grid is off.** See the table below.
2. **Battery**: charge level, capacity and output power.
3. **Devices** and **notifications**. Both are optional.

More batteries that supply the same devices: **Add battery** on the integration page. For a battery that supplies
something else, such as a UPS for the router only, add the integration again.

### How to tell that the grid is off

| You have | Choose |
|---|---|
| a power station with a sensor such as *AC plugged in* | an entity that is on or off |
| voltage at the AC input | power or voltage, lowest value about 100 |
| only the power at the AC input | power or voltage, lowest value about 5. **Check first that it never drops to 0 with the grid on**, a full battery often takes nothing |
| a UPS | the status of the UPS (`OL`, `OB`, `ONBATT` and so on) |
| a smart plug that is not on the battery | the plug, with **An unavailable entity also means an outage** |

A lost connection to the battery is never taken for an outage, unless you turn on that last option.

### Examples of batteries

| Battery | Output power | Notes |
|---|---|---|
| EcoFlow, Bluetti, Anker | total output power | the level at which it switches off is the discharge limit from its app |
| Victron, Huawei, Deye | battery power | turn on *Discharging is shown as a negative number* if it is so in your integration |
| UPS (NUT) | leave empty if there is none | the load is worked out from how fast the battery discharges, so the time left appears after a few minutes |

**Share of the energy that reaches the devices** matters more than it seems. Power stations are at about 85% with a high
load, but often only 60-70% below 200 W. If the battery ends sooner than promised, lower it.

### Add the card

Open a dashboard, select the pencil → **Add card** → **Outage Butler**. There is nothing to fill in.

## Settings

**Settings → Devices & services → Outage Butler → ⚙**, or **Settings** at the bottom of the card.

![Settings menu](docs/img/settings-en.png)

| Menu | What you can change |
|---|---|
| Announced outages | calendars and sensors, how early to warn, how to prepare the battery |
| Warnings and fridge | the levels of the warnings, the action for an almost empty battery, the fridge reminder |
| Devices | power meters, essential devices, what to switch off |
| Notifications | who gets them, quiet hours |
| Extra data for notifications | data for each target, for example `priority: high` |
| How to tell that the grid is off | the entity and the waiting times |

## Announced outages

Outage Butler does not ask grid operators itself. It uses what another integration already knows:

- a **calendar** with outages,
- a **sensor or binary sensor** that has the start and the end in its state or attributes,
- an **iCal address** (ICS).

Such integrations exist for many countries, for example:

| Country | Integration | Choose |
|---|---|---|
| Poland | [Power Outages Poland](https://github.com/maciejparol/ha-poland-power-outages) (PGE, TAURON, Energa, Enea, Stoen) | the calendar |
| Poland | [Tauron Dystrybucja](https://github.com/Eales/tauron-dystrybucja), [Tauron Power Outages](https://github.com/bglowacki/tauron-outages) | the calendar |
| Poland | [Energa Outages](https://github.com/vincentto13/hass-energa-outages) | the sensor |
| Ukraine | [Yasno Outages](https://github.com/denysdovhan/ha-yasno-outages) | the calendar of planned outages |
| Hungary | [Hungarian Power Outages](https://github.com/vbalage/ha-hungarian-power-outages) | the calendar |
| Bulgaria | [Power outages Bulgaria](https://github.com/wildsystems/ws-bg-power-outages) | the calendar |

The formats come from the documentation and code of these projects. If one of them does not work for you, please open an
issue with the attributes of the entity.

A calendar with other events works too: write for example `power, outage` in **Only events with these words**.

**How to prepare** can be any action, for example "set the AC charging speed to maximum" or "turn on charging from the
grid". **Do this when it is over** puts the usual settings back.

## Use in automations

| Entity | What it shows |
|---|---|
| `binary_sensor` Power outage | on in a real outage, never in a test |
| `sensor` Status | `grid`, `outage`, `test` or `no_data` |
| `sensor` Battery, Battery lasts for, Average load | all batteries together |
| `sensor` Outage duration, Energy used in outage | the current outage |
| `sensor` Biggest consumer | with the whole list in `consumers` |
| `sensor` Next announced outage | with `end` and `summary` |
| `sensor` Last outage | with the last 20 reports in `history` |
| `event` Events | `outage_started`, `outage_ended`, `low_battery`, `critical_battery`, `fridge_reminder`, `outage_announced`, `return_expected`, `test_started`, `test_ended` |

Actions: `outage_butler.start_test`, `outage_butler.end_test`, `outage_butler.restore_now`.

## Good to know

- **Home Assistant and the router must be on the battery.** Without power for Home Assistant nothing works, and without
  internet the notifications do not reach your phone.
- If Home Assistant loses power, the outage is finished correctly after it starts again, but the report says "about".
- The time left is an estimate. Do not use it for medical equipment or anything else where safety depends on it.
- Devices without power often report late. Outage Butler waits up to 30 minutes for them before it gives up switching
  them back on.

## Troubleshooting

**False outages.** The entity probably drops for a moment. Increase **Wait before reporting an outage**.

**No time left.** The load is below 1 W or not known. Check the output power of the battery.

**The card is missing from the list.** Reload the page. In the mobile app, reset the frontend cache in the Companion app
settings (Troubleshooting).

## Support

Outage Butler is free. If it helped you through an outage, you can buy me a coffee:

- [buycoffee.to/guciolek](https://buycoffee.to/guciolek)
- [buymeacoffee.com/guciolek](https://buymeacoffee.com/guciolek)

Bug reports and ideas: [GitHub issues](https://github.com/Guciolek/ha-outage-butler/issues).

## License

[MIT](LICENSE)
