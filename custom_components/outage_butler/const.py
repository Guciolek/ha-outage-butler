"""Constants for Outage Butler."""

DOMAIN = "outage_butler"
URL_BASE = "/outage_butler"

SUBENTRY_BATTERY = "battery"

# grid
CONF_METHOD = "method"
METHOD_BINARY = "binary"
METHOD_SENSOR = "sensor"
METHOD_UPS = "ups"
METHODS = (METHOD_BINARY, METHOD_SENSOR, METHOD_UPS)
CONF_GRID_ENTITY = "grid_entity"
CONF_INVERTED = "inverted"
CONF_THRESHOLD = "threshold"
CONF_UNAVAILABLE = "unavailable_is_outage"
CONF_OUTAGE_DELAY = "outage_delay"
CONF_RETURN_DELAY = "return_delay"

# battery subentry
CONF_SOC = "soc_entity"
CONF_CAPACITY = "capacity"
CONF_ENERGY = "energy_entity"
CONF_POWER = "power_entities"
CONF_NEGATIVE = "discharge_negative"
CONF_RESERVE = "reserve"
CONF_EFFICIENCY = "efficiency"

# devices
CONF_ESSENTIAL = "essential"
CONF_CONSUMERS = "consumers"
CONF_SHED = "shed"

# notifications
CONF_TARGETS = "targets"
CONF_EXTRA = "extra"
CONF_QUIET = "quiet"
CONF_QUIET_START = "quiet_start"
CONF_QUIET_END = "quiet_end"
CONF_QUIET_ALLOW = "quiet_allow"

# warnings
CONF_WARN_FIRST = "warn_first"
CONF_WARN_SECOND = "warn_second"
CONF_CRITICAL = "critical"
CONF_CRITICAL_ACTIONS = "critical_actions"
CONF_FRIDGE_HOURS = "fridge_hours"

# announced outages
CONF_SOURCES = "sources"
CONF_ICS = "ics_url"
CONF_FILTER = "filter"
CONF_ALL_DAY = "all_day"
CONF_WARN_HOURS = "warn_hours"
CONF_PREPARE_HOURS = "prepare_hours"
CONF_PREPARE_ACTIONS = "prepare_actions"
CONF_AFTER_ACTIONS = "after_actions"

# kinds of messages, also the types of the event entity
MSG_OUTAGE = "outage_started"
MSG_RETURN = "outage_ended"
MSG_LOW = "low_battery"
MSG_CRITICAL = "critical_battery"
MSG_FRIDGE = "fridge_reminder"
MSG_PLANNED = "outage_announced"
MSG_EXPECTED = "return_expected"
MESSAGES = (
    MSG_OUTAGE,
    MSG_RETURN,
    MSG_LOW,
    MSG_CRITICAL,
    MSG_FRIDGE,
    MSG_PLANNED,
    MSG_EXPECTED,
)
EVENT_TEST_STARTED = "test_started"
EVENT_TEST_ENDED = "test_ended"

DEFAULTS = {
    CONF_INVERTED: False,
    CONF_THRESHOLD: 5,
    CONF_UNAVAILABLE: False,
    CONF_OUTAGE_DELAY: 10,
    CONF_RETURN_DELAY: 60,
    CONF_ESSENTIAL: [],
    CONF_CONSUMERS: [],
    CONF_SHED: [],
    CONF_TARGETS: [],
    CONF_EXTRA: {},
    CONF_QUIET: False,
    CONF_QUIET_START: "22:00:00",
    CONF_QUIET_END: "07:00:00",
    CONF_QUIET_ALLOW: [MSG_OUTAGE, MSG_LOW, MSG_CRITICAL],
    CONF_WARN_FIRST: 20,
    CONF_WARN_SECOND: 10,
    CONF_CRITICAL: 5,
    CONF_CRITICAL_ACTIONS: [],
    CONF_FRIDGE_HOURS: 4,
    CONF_SOURCES: [],
    CONF_ALL_DAY: False,
    CONF_WARN_HOURS: 12,
    CONF_PREPARE_HOURS: 6,
    CONF_PREPARE_ACTIONS: [],
    CONF_AFTER_ACTIONS: [],
}

DONATE_LINKS = (
    "[buycoffee.to](https://buycoffee.to/guciolek) · "
    "[Buy Me a Coffee](https://buymeacoffee.com/guciolek)"
)
