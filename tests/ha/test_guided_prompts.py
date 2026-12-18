"""Prompt-driven zone and timing writes through the fake Envisalink.

The fake panel's keypad answers each key with the display a VISTA-21iP behind
an EVL-4 showed on 2026-12-17 (tests/helpers.py, FakeVistaMenu). Each answer
must go out only after its prompt shows, and anything else stops the write
with nothing more typed and Program Mode in doubt.
"""

from __future__ import annotations

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir

from custom_components.envisalink_field_programmer.const import DOMAIN
from custom_components.envisalink_field_programmer.models import ProgramMode
from tests.helpers import PARTITION_2_DISARMED_READY_FRAME, keypad_frame

from .conftest import setup_entry, unload_entry

ZONE_2 = "*56002**03*1*01*0*1**000*"


def _typed(fake_server) -> str:
    return "".join(
        data.split(",", 1)[1] for code, data in fake_server.received if code == "03"
    )


def _issue(hass, entry):
    return ir.async_get(hass).async_get_issue(
        DOMAIN, f"program_mode_unknown_{entry.entry_id}"
    )


async def _setup(hass, fake_server, **overrides):
    return await setup_entry(
        hass, fake_server, options={"installer_code": "4112"}, **overrides
    )


async def _program_zone_2(hass, entry) -> None:
    await hass.services.async_call(
        DOMAIN,
        "program_zone",
        {
            "entry_id": entry.entry_id,
            "zone_number": 2,
            "zone_type": 3,
            "partition": 1,
            "confirm": True,
        },
        blocking=True,
    )


async def _set_timing(hass, entry, field: str, value: int) -> None:
    await hass.services.async_call(
        DOMAIN,
        "set_system_timing",
        {"entry_id": entry.entry_id, "field": field, "value": value, "confirm": True},
        blocking=True,
    )


@pytest.mark.parametrize("style", ["cid", "keypad"])
async def test_a_zone_write_answers_each_prompt_in_turn(hass, fake_server, style):
    # "keypad" is the VISTA-21iP behind an EVL-4: no Contact ID at all, only
    # the entry prompt, each menu prompt and the disarmed display after *99.
    entry = await _setup(hass, fake_server)
    fake_server.program_mode_style = style
    await _program_zone_2(hass, entry)
    assert _typed(fake_server) == "4112800" + ZONE_2 + "*99"
    zone = fake_server.menu.zones[2]
    assert (zone.zone_type, zone.partition, zone.report) == (3, 1, "01")
    assert (zone.hardwire, zone.response) == ("0", "1")
    assert 1 not in fake_server.menu.zones
    assert entry.runtime_data.data.system.program_mode is ProgramMode.CLOSED
    assert _issue(hass, entry) is None
    await unload_entry(hass, entry)


async def test_another_partition_s_displays_are_not_prompts(hass, fake_server):
    # Partition 2's keypad keeps showing its own display; only the partition in
    # Program Mode answers the walk.
    entry = await _setup(hass, fake_server, num_partitions=2)
    fake_server.program_mode_style = "keypad"
    fake_server.extra_reports = {
        "4112800*": PARTITION_2_DISARMED_READY_FRAME,
        "4112800*56002*": PARTITION_2_DISARMED_READY_FRAME,
    }
    await _program_zone_2(hass, entry)
    assert _typed(fake_server) == "4112800" + ZONE_2 + "*99"
    assert _issue(hass, entry) is None
    await unload_entry(hass, entry)


async def test_a_summary_for_another_zone_stops_with_program_mode_in_doubt(
    hass, fake_server
):
    entry = await _setup(hass, fake_server)
    fake_server.menu.summary_zone = 1
    with pytest.raises(HomeAssistantError) as raised:
        await _program_zone_2(hass, entry)
    assert raised.value.translation_key == "guided_prompt_mismatch"
    assert raised.value.translation_placeholders == {
        "expected": "Zn ZT summary for zone 02",
        "seen": "Zn ZT P RC HW:RT01 01 1 10 EL:1",
    }
    assert "*99" in str(raised.value)
    # Nothing after the * that asked for zone 02, and no *99.
    assert _typed(fake_server) == "4112800*56002*"
    assert entry.runtime_data.data.system.program_mode is ProgramMode.DOUBT
    assert _issue(hass, entry) is not None
    await unload_entry(hass, entry)


async def test_a_quiet_keypad_stops_with_program_mode_in_doubt(hass, fake_server):
    entry = await _setup(hass, fake_server)
    fake_server.menu.silent_after = 8  # quiet from the zone type's first digit
    with pytest.raises(HomeAssistantError) as raised:
        await _program_zone_2(hass, entry)
    assert raised.value.translation_key == "guided_prompt_timeout"
    assert raised.value.translation_placeholders == {
        "expected": "02 Zone Type 03",
        "seen": "02 Zone Type Entry/Exit 1 01",
        "seconds": "1",
    }
    assert _typed(fake_server) == "4112800*56002**03"
    assert entry.runtime_data.data.system.program_mode is ProgramMode.DOUBT
    assert _issue(hass, entry) is not None
    await unload_entry(hass, entry)


async def test_the_failed_write_s_stray_star_is_not_sent(hass, fake_server):
    # 2026-12-17: the blind "0*" at SET TO CONFIRM took zone 01, and every key
    # after it answered the prompt before. The panel moves on at "0" alone.
    entry = await _setup(hass, fake_server)
    await _program_zone_2(hass, entry)
    typed = _typed(fake_server)
    assert typed.startswith("4112800*56002*")
    assert "*560*" not in typed
    assert "CUSTOM" not in "".join(data for _, data in fake_server.received)
    assert sorted(fake_server.menu.zones) == [2]
    await unload_entry(hass, entry)


async def test_an_entry_delay_writes_partition_1_and_keeps_partition_2(
    hass, fake_server
):
    entry = await _setup(hass, fake_server)
    fake_server.menu.timing["35"] = list("3045")
    await _set_timing(hass, entry, "35", 60)
    assert _typed(fake_server) == "4112800*3560**99"
    assert fake_server.menu.timing["35"] == list("6045")
    assert _issue(hass, entry) is None
    await unload_entry(hass, entry)


async def test_a_delay_prompt_that_does_not_show_the_digit_stops(hass, fake_server):
    # The prompt shows each digit as it goes in; a panel that showed something
    # else has taken a different key.
    entry = await _setup(hass, fake_server)
    fake_server.menu.silent_after = 3  # the scripted answer to "6" is replaced
    fake_server.extra_reports = {
        "4112800*356": keypad_frame("05", f"{'Entry 1 Dly 1 2':<30}05")
    }
    with pytest.raises(HomeAssistantError) as raised:
        await _set_timing(hass, entry, "35", 60)
    assert raised.value.translation_key == "guided_prompt_timeout"
    assert raised.value.translation_placeholders["expected"] == "Entry 1 Dly 1 2 06"
    assert _typed(fake_server) == "4112800*356"
    assert _issue(hass, entry) is not None
    await unload_entry(hass, entry)


async def test_auto_stay_arm_moves_on_to_the_next_field_by_itself(hass, fake_server):
    # The panel leaves *84 after its digit and shows *85; only "*" is typed
    # there, so *85 keeps its value.
    entry = await _setup(hass, fake_server)
    fake_server.menu.auto_stay = "3"
    await _set_timing(hass, entry, "84", 0)
    assert _typed(fake_server) == "4112800*840**99"
    assert fake_server.menu.auto_stay == "0"
    assert fake_server.menu.cross_zone == "00"
    assert _issue(hass, entry) is None
    assert entry.runtime_data.data.system.program_mode is ProgramMode.CLOSED
    await unload_entry(hass, entry)


@pytest.mark.parametrize("model", ["vista_20p", "vista_15p", "vista_10p"])
async def test_auto_stay_arm_is_refused_where_the_next_field_is_not_known(
    hass, fake_server, model
):
    entry = await _setup(hass, fake_server, panel_model=model)
    with pytest.raises(ServiceValidationError) as raised:
        await _set_timing(hass, entry, "84", 1)
    assert raised.value.translation_key == "auto_stay_not_on_model"
    assert _typed(fake_server) == ""
    await unload_entry(hass, entry)


async def test_an_auto_stay_value_out_of_range_is_refused(hass, fake_server):
    entry = await _setup(hass, fake_server)
    with pytest.raises(ServiceValidationError) as raised:
        await _set_timing(hass, entry, "84", 9)
    assert raised.value.translation_key == "invalid_timing_value"
    assert _typed(fake_server) == ""
    await unload_entry(hass, entry)
