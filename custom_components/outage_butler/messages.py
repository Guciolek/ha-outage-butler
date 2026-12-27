"""Texts of the notifications, in English and Polish."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.util import dt as dt_util

TEXTS = {
    "en": {
        "test": "TEST: ",
        "test_note": "This is only a test, the grid is fine and nothing was switched off.",
        "outage_title": "Power outage",
        "outage": "No power from the grid since {time}.",
        "outage_test": "This is what an outage message looks like.",
        "battery": "Battery {soc}%.",
        "battery_runtime": "Battery {soc}%, enough for about {runtime}.",
        "shedding": "Switching off: {names}.",
        "shedding_test": "In a real outage I would switch off: {names}.",
        "expected": "Expected back at {time}.",
        "expected_title": "Power expected back at {time}",
        "low_title": "Battery at {soc}%",
        "low": "Enough for about {runtime}.",
        "low_unknown": "The grid is still off. Switch off what you do not need.",
        "advice": "Switching off {name} gives about {minutes} more.",
        "critical_title": "Battery almost empty: {soc}%",
        "critical": "The power from the battery will end soon.",
        "critical_action": "Running the action you prepared for this moment.",
        "fridge_title": "Remember the fridge",
        "fridge": "No power for {duration}. If the fridge is not on the battery, keep it closed and check the food.",
        "return_title": "Power is back",
        "return": "The outage lasted {duration}.",
        "return_about": "The outage lasted about {duration}. Home Assistant was off for a part of it.",
        "used": "Battery used: {percent}%{energy}, lowest level {lowest}%.",
        "restoring": "Switching back on: {names}.",
        "planned_title": "Power outage planned {when}",
        "reported_title": "Power outage reported",
        "reported": "Your area has a reported outage: {when}.",
        "preparing": "Preparing the battery now.",
        "prepare_title": "Preparing for the power outage",
        "prepare": "Planned: {when}.",
        "now_battery": "Battery now {soc}%.",
        "summary_title": "While it was quiet",
        "today": "today", "tomorrow": "tomorrow",
    },
    "pl": {
        "test": "TEST: ",
        "test_note": "To tylko test: prąd w sieci jest i nic nie zostało wyłączone.",
        "outage_title": "Brak prądu",
        "outage": "Od {time} nie ma prądu z sieci.",
        "outage_test": "Tak wygląda wiadomość o braku prądu.",
        "battery": "Bateria: {soc}%.",
        "battery_runtime": "Bateria: {soc}%, wystarczy na około {runtime}.",
        "shedding": "Wyłączam: {names}.",
        "shedding_test": "Przy prawdziwej awarii wyłączę: {names}.",
        "expected": "Prąd ma wrócić o {time}.",
        "expected_title": "Prąd ma wrócić o {time}",
        "low_title": "Bateria: {soc}%",
        "low": "Wystarczy na około {runtime}.",
        "low_unknown": "Prądu w sieci nadal nie ma. Wyłącz to, co niepotrzebne.",
        "advice": "Wyłączenie „{name}” da około {minutes} więcej.",
        "critical_title": "Bateria prawie pusta: {soc}%",
        "critical": "Prąd z baterii zaraz się skończy.",
        "critical_action": "Uruchamiam czynności przygotowane na ten moment.",
        "fridge_title": "Pamiętaj o lodówce",
        "fridge": "Prądu nie ma już {duration}. Jeśli lodówka nie działa z baterii, nie otwieraj jej bez potrzeby i sprawdź jedzenie.",
        "return_title": "Prąd wrócił",
        "return": "Przerwa trwała {duration}.",
        "return_about": "Przerwa trwała około {duration}. Przez część tego czasu Home Assistant był wyłączony.",
        "used": "Zużycie baterii: {percent}%{energy}, najniższy poziom {lowest}%.",
        "restoring": "Włączam z powrotem: {names}.",
        "planned_title": "Planowane wyłączenie prądu {when}",
        "reported_title": "Zgłoszona awaria prądu",
        "reported": "W Twojej okolicy zgłoszono brak prądu: {when}.",
        "preparing": "Przygotowuję baterię.",
        "prepare_title": "Przygotowanie do wyłączenia prądu",
        "prepare": "Planowane: {when}.",
        "now_battery": "Bateria teraz: {soc}%.",
        "summary_title": "W czasie ciszy",
        "today": "dziś", "tomorrow": "jutro",
    },
}  # fmt: skip


def duration(minutes: float) -> str:
    """Write 135 minutes as 2 h 15 min."""
    hours, rest = divmod(max(0, round(minutes)), 60)
    if hours >= 48:
        return f"{round(hours / 24)} d"
    if not hours:
        return f"{rest} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"


class Texts:
    """Texts in the language of this Home Assistant."""

    def __init__(self, language: str) -> None:
        """Pick the language, English when there is no translation."""
        self._texts = TEXTS.get(language.partition("-")[0], TEXTS["en"])

    def __call__(self, key: str, **values: object) -> str:
        """Return one text."""
        return self._texts[key].format(**values)

    def clock(self, moment: datetime) -> str:
        """Return local time, with the day when it is not today."""
        local = dt_util.as_local(moment)
        day = local.date() - dt_util.now().date()
        clock = f"{local:%H:%M}"
        return clock if not day else f"{self._day(local, day)} {clock}"

    def _day(self, local: datetime, distance: timedelta) -> str:
        if distance.days in (0, 1):
            return self._texts["tomorrow" if distance.days else "today"]
        return (
            f"{local.day}.{local:%m}"
            if self._texts is TEXTS["pl"]
            else f"{local.day} {local:%b}"
        )

    def window(self, start: datetime, end: datetime | None) -> str:
        """Return for example "tomorrow 08:00–14:00"."""
        local = dt_util.as_local(start)
        text = f"{self._day(local, local.date() - dt_util.now().date())} {local:%H:%M}"
        if end is None:
            return text
        last = dt_util.as_local(end)
        if last.date() == local.date():
            return f"{text}–{last:%H:%M}"
        return f"{text} – {self._day(last, last.date() - dt_util.now().date())} {last:%H:%M}"
