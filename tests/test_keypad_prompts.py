"""The prompt-driven walk against the scripted VISTA-21iP menu.

The fake menu in tests/helpers.py answers each key with the display the panel
showed after it on 2026-12-17. These tests drive the walk straight against it,
with no connection in between; tests/ha/test_field_programming_services.py
drives the same menu through the fake Envisalink.
"""

from __future__ import annotations

import asyncio
import pathlib

import pytest

from tests import pure
from tests.helpers import FakeVistaMenu

field_programming = pure.load("field_programming")
keypad_prompts = pure.load("keypad_prompts")

KeypadDisplay = keypad_prompts.KeypadDisplay
PromptNotSeen = keypad_prompts.PromptNotSeen
walk_prompts = keypad_prompts.walk_prompts
SystemTimingField = field_programming.SystemTimingField
ZoneConnection = field_programming.ZoneConnection
ZoneDoubling = field_programming.ZoneDoubling
ZoneProgram = field_programming.ZoneProgram

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def _display(frame: str) -> KeypadDisplay:
    """A %00 frame as the coordinator hands it to the walk."""
    fields = frame.strip("%$").split(",", 5)
    return KeypadDisplay(fields[3], fields[5])


class Panel:
    """The fake menu behind a keypad: keys in, displays out, in order."""

    def __init__(self, menu: FakeVistaMenu | None = None) -> None:
        self.menu = menu or FakeVistaMenu()
        self.menu.enter()
        self.sent = ""
        self._queue: asyncio.Queue[KeypadDisplay] = asyncio.Queue()

    async def type_keys(self, keys: str) -> None:
        for key in keys:
            self.sent += key
            for frame in self.menu.press(key):
                self._queue.put_nowait(_display(frame))

    async def next_display(self, seconds: float) -> KeypadDisplay | None:
        try:
            async with asyncio.timeout(seconds):
                return await self._queue.get()
        except TimeoutError:
            return None

    async def walk(self, stops, timeout: float = 1.0) -> None:
        await walk_prompts(stops, self.type_keys, self.next_display, timeout=timeout)


def _zone(zone: int, layout=None, doubling=None, **values):
    program = ZoneProgram(
        **{"zone_number": zone, "zone_type": 3, "partition": 1, **values}
    )
    return field_programming.zone_program_stops(
        program,
        layout or field_programming.VISTA_20P_21IP_ZONES,
        doubling or ZoneDoubling.OFF,
    )


async def test_a_zone_write_types_each_answer_after_its_prompt():
    panel = Panel()
    await panel.walk(
        _zone(
            2,
            zone_type=1,
            hardwire_type=field_programming.HardwireType.ZONE_DOUBLING,
            response_time=field_programming.ResponseTime.MS_350,
            doubling=ZoneDoubling.ON,
        )
    )
    # The keys Lewis's walk and the driven run used, with values only at the
    # prompts the write sets and no * after SET TO CONFIRM 0 or PROGRAM ALPHA 0.
    assert panel.sent == "*560" + "02*" + "*" + "01*1*01*3*1*" + "*" + "0" + "00" + "*"
    assert panel.menu.state == "field"
    zone = panel.menu.zones[2]
    assert (zone.zone_type, zone.partition, zone.report) == (1, 1, "01")
    assert (zone.hardwire, zone.response) == ("3", "1")
    assert 1 not in panel.menu.zones  # zone 1 untouched


async def test_zone_1_has_no_hardwire_prompt():
    panel = Panel()
    await panel.walk(_zone(1, response_time=field_programming.ResponseTime.MS_10))
    assert panel.sent == "*56001**03*1*01*0**000*"
    assert panel.menu.zones[1].response == "0"


async def test_a_doubled_zone_goes_from_report_code_to_the_summary():
    panel = Panel(FakeVistaMenu(doubled_zones=range(10, 17)))
    await panel.walk(_zone(12, doubling=ZoneDoubling.ON))
    assert panel.sent == "*56012**03*1*01**000*"
    assert panel.menu.zones[12].zone_type == 3


async def test_an_expansion_zone_answers_input_type():
    panel = Panel()
    await panel.walk(_zone(20, connection=ZoneConnection.WIRED_EXPANDER))
    assert panel.sent == "*56020**03*1*01*2**000*"


@pytest.mark.parametrize(
    ("layout", "menu", "keys"),
    [
        (
            field_programming.VISTA_15P_ZONES,
            FakeVistaMenu(
                partition_prompt=False,
                board_zones=range(1, 7),
                hardwire_zones=range(2, 7),
            ),
            "*56001**03*01*1**000*",
        ),
        (
            field_programming.VISTA_10P_ZONES,
            FakeVistaMenu(
                partition_prompt=False,
                board_zones=range(1, 7),
                hardwire_zones=range(1, 7),
            ),
            "*56001**03*01*0*1**000*",
        ),
    ],
)
async def test_the_15p_and_10p_prompt_lists(layout, menu, keys):
    panel = Panel(menu)
    await panel.walk(_zone(1, layout=layout))
    assert panel.sent == keys


async def test_a_prompt_that_takes_its_digits_gets_no_star():
    # No captured prompt did this; if one does, its * would answer the next.
    panel = Panel(FakeVistaMenu(auto_advance={"partition"}))
    await panel.walk(_zone(2))
    assert panel.sent == "*56002**03*1" + "01*0*1**000*"


async def test_a_summary_for_another_zone_stops_the_walk():
    menu = FakeVistaMenu(summary_zone=1)
    panel = Panel(menu)
    with pytest.raises(PromptNotSeen) as raised:
        await panel.walk(_zone(2))
    assert not raised.value.timed_out
    assert raised.value.expected == "Zn ZT summary for zone 02"
    assert raised.value.seen.text() == "Zn ZT P RC HW:RT01 01 1 10 EL:1"
    # Nothing after the * that asked for zone 02's summary.
    assert panel.sent == "*56002*"


async def test_a_quiet_panel_stops_the_walk():
    panel = Panel(FakeVistaMenu(silent_after=6))
    with pytest.raises(PromptNotSeen) as raised:
        await panel.walk(_zone(2), timeout=0.05)
    assert raised.value.timed_out
    assert raised.value.expected == "Zn ZT summary for zone 02"
    assert raised.value.seen.text() == "Enter Zn Num. (00=Quit) 02"
    assert panel.sent == "*56002*"


async def test_a_delay_write_sets_partition_1_only():
    panel = Panel()
    await panel.walk(
        field_programming.system_timing_stops(SystemTimingField.ENTRY_DELAY_1, 60)
    )
    assert panel.sent == "*3560*"
    assert panel.menu.timing["35"] == list("6000")
    assert panel.menu.state == "field"


async def test_a_delay_of_the_same_two_digits():
    panel = Panel()
    await panel.walk(
        field_programming.system_timing_stops(SystemTimingField.EXIT_DELAY, 55)
    )
    assert panel.sent == "*3455*"
    assert panel.menu.timing["34"] == list("5500")


def test_the_blind_string_of_the_failed_write_lands_a_prompt_late():
    # The fake reproduces the 2026-12-17 failure: "0*" at SET TO CONFIRM takes
    # the filled-in zone 01, and "1*" lands on PROGRAM ALPHA.
    menu = FakeVistaMenu()
    menu.enter()
    shown = [frame for key in "*560*02**03*1*1*0*1*0*00*" for frame in menu.press(key)]
    alphas = [_display(frame).text() for frame in shown]
    assert "Zn ZT P RC HW:RT01 01 1 10 EL:1" in alphas
    assert "CUSTOM? 00" in alphas
    assert 2 not in menu.zones


async def test_the_walk_does_not_send_the_stray_star():
    panel = Panel()
    await panel.walk(_zone(2))
    # SET TO CONFIRM gets "0" alone: the next key is the zone number.
    assert panel.sent.startswith("*56002*")
    assert "0*02" not in panel.sent
    assert 1 not in panel.menu.zones
    assert panel.menu.zones[2].zone_type == 3


def _shown_after(fixture: str) -> list[tuple[str, set[str]]]:
    """Each key a driven run typed, with the displays the panel showed after it."""
    lines = (FIXTURES / fixture).read_text().splitlines()
    shown_after: list[tuple[str, set[str]]] = []
    for line in lines:
        _, _, rest = line.partition(" ")
        if rest.startswith("SENT "):
            shown_after.append((rest.removeprefix("SENT "), set()))
        elif rest.startswith("%00") and shown_after:
            shown_after[-1][1].add(_display(rest).text())
    return shown_after


def test_the_fake_answers_like_the_driven_run():
    # Each key of the driven run, typed into the fake, gets the displays the
    # panel showed after it (a blinking cursor's repeats aside).
    shown_after = _shown_after("vista21ip-driven-20261217.log")
    menu = FakeVistaMenu()
    zone_2 = menu.zone_values(2)
    zone_2.zone_type, zone_2.hardwire = 1, "3"
    menu.enter()
    keys = ""
    for key, panel in shown_after:
        if key == "#":
            break  # the #35 review that followed is not scripted
        keys += key
        assert {_display(f).text() for f in menu.press(key)} == panel, keys
    assert keys == "*56002**01*1*01*3*1**0" + "00*35" + "60*"


def test_the_fake_answers_like_the_driven_auto_stay_run():
    # The *84 write of 2026-12-17: the digit shows, then the panel moves on
    # to *85 by itself, and "*" there returns to Field?.
    menu = FakeVistaMenu()
    menu.enter()
    keys = ""
    for key, panel in _shown_after("vista21ip-driven-84-20261217.log"):
        if key == "#":
            break  # the #84 and #85 reviews that followed are not scripted
        keys += key
        assert {_display(f).text() for f in menu.press(key)} == panel, keys
    assert keys == "*840*"
    assert menu.auto_stay == "0"
    assert menu.cross_zone == "00"


def _auto_stay(value: int, after=None):
    return field_programming.system_timing_stops(
        SystemTimingField.AUTO_STAY_ARM,
        value,
        after_auto_stay=after or field_programming.CROSS_ZONE_TIMER_PROMPT,
    )


async def test_auto_stay_arm_is_written_and_the_next_field_left_alone():
    panel = Panel()
    panel.menu.auto_stay = "3"
    await panel.walk(_auto_stay(1))
    assert panel.sent == "*841*"
    assert panel.menu.auto_stay == "1"
    assert panel.menu.cross_zone == "00"
    assert panel.menu.state == "field"


async def test_auto_stay_arm_stops_when_another_field_follows():
    # A model whose field after *84 is not the one expected: the walk stops
    # at the display it did not expect, with no key typed on that field.
    other = keypad_prompts.Prompt("Exit Delay 1 2", r"Exit Delay 1 2\s*\S*")
    panel = Panel()
    with pytest.raises(PromptNotSeen) as raised:
        await panel.walk(_auto_stay(2, after=other))
    assert raised.value.expected == "Exit Delay 1 2"
    assert raised.value.seen.text() == "Cross Zn Timer 00"
    assert not raised.value.timed_out
    assert panel.sent == "*842"


async def test_auto_stay_arm_stops_when_the_panel_does_not_move_on():
    panel = Panel(FakeVistaMenu(silent_after=3))
    with pytest.raises(PromptNotSeen) as raised:
        await panel.walk(_auto_stay(2), timeout=0.05)
    assert raised.value.timed_out
    assert raised.value.expected == "Cross Zn Timer"
    assert panel.sent == "*842"
