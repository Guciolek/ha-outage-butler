"""Reading announced outages in the formats that are out there."""

from datetime import UTC, datetime, timedelta

import pytest

from homeassistant.core import State

from custom_components.outage_butler.announcements import (
    OutageWindow,
    SourceError,
    merge,
    parse_moment,
    read_ics,
    windows_from_state,
)

START = datetime(2027, 1, 20, 7, 0, tzinfo=UTC)
END = datetime(2027, 1, 20, 13, 0, tzinfo=UTC)
A = {"start": START.isoformat(), "end": END.isoformat()}

ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
BEGIN:VEVENT
UID:1
DTSTAMP:20270101T000000Z
DTSTART:20270120T070000Z
DTEND:20270120T130000Z
SUMMARY:Grid maintenance
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTAMP:20270101T000000Z
DTSTART:20270121T070000Z
DTEND:20270121T130000Z
STATUS:CANCELLED
SUMMARY:Called off
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTAMP:20270101T000000Z
DTSTART;VALUE=DATE:20270122
DTEND;VALUE=DATE:20270123
SUMMARY:Whole day
END:VEVENT
END:VCALENDAR
"""


@pytest.mark.parametrize(
    "attributes",
    [
        A,
        {"start_date": A["start"], "end_date": A["end"], "outage_guid": "x"},
        {"next_start": A["start"], "next_end": A["end"], "outage_count": 1},
        {"planned_outages": [{"start_date": A["start"], "end_date": A["end"]}]},
        {"outages": [{"start_time": A["start"], "end_time": A["end"]}]},
        {"outages": [{"startDate": A["start"], "endDate": A["end"]}]},
        {"outages": [{"start": START, "end": END}]},
    ],
)
def test_attributes_of_outage_integrations(attributes):
    (window,) = windows_from_state(State("sensor.outages", "1", attributes))
    assert (window.start, window.end) == (START, END)


def test_state_with_time_only():
    (window,) = windows_from_state(State("sensor.next_outage", A["start"]))
    assert (window.start, window.end) == (START, None)


def test_binary_sensor_without_times():
    on = State("binary_sensor.outage", "on")
    (window,) = windows_from_state(on)
    assert window.end is None
    assert window.key == "binary_sensor.outage"
    assert windows_from_state(State("binary_sensor.outage", "off")) == []


def test_nothing_to_read():
    assert windows_from_state(State("sensor.outages", "0", {"outages": []})) == []
    assert windows_from_state(State("sensor.outages", "none")) == []
    cancelled = {**A, "status": "cancelled"}
    assert windows_from_state(State("sensor.outages", "1", cancelled)) == []
    wrong = {"start": A["end"], "end": A["start"]}
    assert windows_from_state(State("sensor.outages", "1", wrong)) == []


def test_moments(hass):
    assert parse_moment("2027-01-20") is None
    assert parse_moment("12.5") is None
    assert parse_moment(START.timestamp()) == START
    assert parse_moment(START.timestamp() * 1000) == START
    assert parse_moment("2027-01-20T07:00:00Z") == START


def test_ics():
    now = datetime(2027, 1, 15, tzinfo=UTC)
    (window,) = read_ics(ICS, now, all_day=False)
    assert (window.start, window.end) == (START, END)
    assert window.summary == "Grid maintenance"
    assert len(read_ics(ICS, now, all_day=True)) == 2
    with pytest.raises(SourceError):
        read_ics("<html>Log in</html>", now, all_day=False)


def test_merge_same_outage():
    hour = timedelta(hours=1)
    merged = merge(
        [
            OutageWindow(START + 10 * hour, END + 10 * hour),
            OutageWindow(START + hour, END + hour, "text"),
            OutageWindow(START, END),
        ]
    )
    assert [(w.start, w.end, w.summary) for w in merged] == [
        (START, END + hour, "text"),
        (START + 10 * hour, END + 10 * hour, ""),
    ]
