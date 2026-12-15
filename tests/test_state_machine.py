"""Tests for folding TPIEvents into VistaState.

Icon-LED hex values below are built by hand from ICON_LED_BITS so each
scenario documents exactly which flags are set. See const.py for the bit
assignments and client.py/state_machine.py module docstrings for how this
maps to a real keypad update.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests import pure

build_event = pure.load("client").build_event
ICON_LED_BITS = pure.load("const").ICON_LED_BITS
VistaState = pure.load("models").VistaState
ProgramMode = pure.load("models").ProgramMode
_state_machine = pure.load("state_machine")
apply_event = _state_machine.apply_event
program_mode_report = _state_machine.program_mode_report
ProgramModeReport = _state_machine.ProgramModeReport


def _state(num_zones: int = 4) -> VistaState:
    return VistaState.create(num_partitions=2, num_zones=num_zones)


def _icon_hex(*flags: str) -> str:
    value = 0
    for flag in flags:
        value |= 1 << ICON_LED_BITS[flag]
    return f"{value:04x}"


def _keypad_update(partition: int, *flags: str, alpha: str = "STATUS"):
    return build_event("%00", f"{partition},{_icon_hex(*flags)},0,00,{alpha}")


def test_ready_idle_partition():
    state = _state()
    apply_event(state, _keypad_update(1, "ready", "ac_present", alpha="READY"))
    partition = state.partition(1)
    assert partition.ready is True
    assert partition.ac_present is True
    assert partition.armed is False
    assert partition.arm_state == "disarmed"


# Exact frames from pyenvisalink's Honeywell frame-parsing tests.
HONEYWELL_KEYPAD_FRAMES = (
    (b"%00,01,1C08,08,00,****DISARMED****  Ready to Arm  $", "disarmed"),
    (b"%00,01,0008,30,00,FAULT 30                        $", "disarmed"),
    (b"%00,01,0008,05,00,FAULT 05                        $", "disarmed"),
)


@pytest.mark.parametrize("frame,arm_state", HONEYWELL_KEYPAD_FRAMES)
def test_real_honeywell_keypad_frame_makes_partition_fresh(frame, arm_state):
    from custom_components.envisalink_field_programmer.client import EnvisalinkClient

    state = _state()
    client = EnvisalinkClient(
        "unused", 0, "unused", event_callback=lambda event: apply_event(state, event)
    )
    assert client._consume_buffer(frame.decode("ascii")) == ""
    assert state.partition(1).fresh
    assert state.partition(1).arm_state == arm_state


def test_one_digit_keypad_partition_still_works():
    state = _state()
    apply_event(state, _keypad_update(1, "ready"))
    assert state.partition(1).fresh


@pytest.mark.parametrize("partition", ["00", "09", "001", "10", "1 ", "+1"])
def test_non_wire_partition_fields_do_not_refresh_state(partition):
    state = _state()
    apply_event(state, build_event("%00", f"{partition},0008,0,00,READY"))
    assert not state.partition(1).fresh


def test_overlength_alpha_does_not_refresh_state():
    state = _state()
    apply_event(state, build_event("%00", f"01,0008,0,00,{'X' * 33}"))
    assert not state.partition(1).fresh


def test_fake_panel_reports_two_digit_partition_by_default():
    from tests.helpers import FakeEnvisalinkServer

    fake = FakeEnvisalinkServer(password="unused")
    assert fake._partition_answer("01", "1").startswith("%00,01,")


def test_armed_away():
    state = _state()
    apply_event(
        state, _keypad_update(1, "armed_away", "ac_present", alpha="ARMED AWAY")
    )
    partition = state.partition(1)
    assert partition.armed is True
    assert partition.arm_state == "armed_away"


def test_armed_stay_with_zero_entry_delay_is_armed_night():
    state = _state()
    apply_event(
        state,
        _keypad_update(1, "armed_stay", "armed_zero_entry_delay", "ac_present"),
    )
    partition = state.partition(1)
    assert partition.armed is True
    assert partition.arm_state == "armed_night"


def test_armed_stay_alone_is_armed_home():
    state = _state()
    apply_event(state, _keypad_update(1, "armed_stay", "ac_present"))
    assert state.partition(1).arm_state == "armed_home"


def test_alarm_flag():
    state = _state()
    apply_event(state, _keypad_update(1, "alarm"))
    assert state.partition(1).alarm is True


def test_exit_delay_detected_from_alpha_text():
    state = _state()
    apply_event(state, _keypad_update(1, alpha="You may exit now"))
    assert state.partition(1).exit_delay is True

    apply_event(state, _keypad_update(1, "ready", alpha="READY"))
    assert state.partition(1).exit_delay is False


def test_bypass_active_clears_zone_bypass_flags_for_partition():
    state = _state()
    apply_event(state, _keypad_update(1, "bypass", "ac_present", alpha="BYPASS"))
    assert state.partition(1).bypass_active is True

    # Simulate the coordinator's optimistic bypass tracking having marked a
    # zone bypassed earlier.
    zone = state.zone(1)
    zone.partition = 1
    zone.bypassed = True

    apply_event(state, _keypad_update(1, "ac_present", alpha="READY"))
    assert state.partition(1).bypass_active is False
    assert state.zone(1).bypassed is False


def test_zone_timer_dump_marks_recently_faulted_zones_open():
    state = _state()
    # Wire bytes are little-endian; FEFF -> raw 0xFFFE -> 1 tick -> open.
    # 0000 -> raw 0x0000 -> 65535 ticks -> closed.
    hex_string = "FEFF" + "0000" + "FEFF" + "0000"
    apply_event(state, build_event("%FF", hex_string))

    assert state.zone(1).open is True
    assert state.zone(1).seconds_since_fault == 5
    assert state.zone(2).open is False
    assert state.zone(3).open is True
    assert state.zone(4).open is False


def test_program_mode_reports_are_627_628_and_a_tracked_armed_partition():
    def report(event):
        return program_mode_report(event, 2)

    # qualifier(1) + cid_event(627, Program Mode Entry) + partition(01) + zone_or_user(000)
    assert report(build_event("%03", "1" + "627" + "01" + "000")) is (
        ProgramModeReport.OPENED
    )
    assert report(build_event("%03", "1" + "628" + "01" + "000")) is (
        ProgramModeReport.CLOSED
    )
    assert report(_keypad_update(1, "armed_away")) is ProgramModeReport.ARMED
    assert report(_keypad_update(2, "armed_stay")) is ProgramModeReport.ARMED
    # Untracked, garbled or missing partitions, a disarmed partition, and
    # other CID events say nothing about Program Mode.
    for event in (
        _keypad_update(3, "armed_away"),
        _keypad_update(0, "armed_away"),
        build_event("%00", "x,4,0,00,ARMED AWAY"),
        build_event("%00", "1,4,0,00"),
        _keypad_update(1, "ready"),
        build_event("%03", "1" + "110" + "01" + "000"),
        build_event("%03", "1xxx01000"),
        build_event("%FF", "FEFF"),
    ):
        assert report(event) is None, event


def test_the_keypad_display_reports_program_mode_on_a_vista_21ip():
    # Frames captured from a VISTA-21iP behind an EVL-4 on 2026-12-13, which
    # sent no CID 627 or 628 for Program Mode.
    def report(payload):
        return program_mode_report(build_event("%00", payload), 1)

    assert report("01,0040,20,00,Installer Code                20") is (
        ProgramModeReport.OPENED
    )
    assert report("01,1C08,08,00,****DISARMED****  Ready to Arm  ") is (
        ProgramModeReport.NORMAL
    )
    # The prompt text without its field, or the field without the prompt,
    # and a not-ready display say nothing about Program Mode.
    for payload in (
        "01,0040,08,00,Installer Code                20",
        "01,0040,20,00,FAULT 20 GARAGE DOOR",
        "01,0008,08,00,FAULT 03 FRONT DOOR",
    ):
        assert report(payload) is None, payload
    # An untracked partition's prompt is not this entry's report.
    assert (
        program_mode_report(
            build_event("%00", "02,0040,20,00,Installer Code                20"), 1
        )
        is None
    )


def test_the_program_mode_field_prompt_is_a_valid_keypad_update():
    # Frames captured from a VISTA-21iP behind an EVL-4 on 2026-12-13: the
    # "Field?" prompt carries hex digits where a zone number usually is.
    invalid_keypad_field = _state_machine.invalid_keypad_field
    for payload in (
        "01,0C40,FF,00,Field?                          ",
        "01,0840,F9,00,Field?                         9",
    ):
        assert invalid_keypad_field(build_event("%00", payload)) is None, payload
        assert program_mode_report(build_event("%00", payload), 1) is None, payload
    for payload in (
        "01,0C40,F,00,Field?",
        "01,0C40,FFF,00,Field?",
        "01,0C40,GG,00,Field?",
    ):
        assert invalid_keypad_field(build_event("%00", payload)) == (
            "zone_or_beep_field",
            len(payload.split(",")[2]),
        ), payload


def test_folding_events_leaves_the_stored_program_mode_alone():
    # The coordinator stores Program Mode; the fold only reports it.
    state = _state()
    apply_event(state, build_event("%03", "1" + "627" + "01" + "000"))
    apply_event(state, _keypad_update(1, "armed_away"))
    assert state.system.program_mode is ProgramMode.CLOSED


def test_an_untracked_partition_changes_nothing():
    state = _state()
    apply_event(state, _keypad_update(3, "armed_away"))
    apply_event(state, build_event("%03", "3" + "401" + "03" + "005"))
    assert set(state.partitions) == {1, 2}


def test_arm_disarm_cid_event_tracks_last_user():
    state = _state()
    # qualifier=3 (closing/arm), cid_event=401 (an arm/disarm CID code),
    # partition=01, user=005.
    apply_event(state, build_event("%03", "3" + "401" + "01" + "005"))
    assert state.partition(1).last_armed_by_user == "005"

    # qualifier=1 (opening/disarm)
    apply_event(state, build_event("%03", "1" + "401" + "01" + "005"))
    assert state.partition(1).last_disarmed_by_user == "005"
    assert state.partition(1).last_user == "005"


def test_unknown_event_is_ignored_without_error():
    state = _state()
    apply_event(state, build_event("%20", "whatever"))  # must not raise


def test_zone_state_and_partition_state_change_are_noops():
    state = _state()
    apply_event(state, build_event("%01", "0000000000000000"))
    apply_event(state, build_event("%02", "1"))  # must not raise, no effect


def test_a_malformed_icon_field_leaves_every_flag_off():
    # The keybus can corrupt a frame. A bad hex field is discarded.
    state = _state()
    apply_event(state, build_event("%00", "1,zz,0,00,READY"))
    partition = state.partition(1)
    assert partition.ready is False
    assert partition.armed is False
    assert partition.fresh is False


@pytest.mark.parametrize(
    "raw",
    [
        "x,1008,0,00,READY",
        ",1008,0,00,READY",
        "1,,0,00,READY",
        "1,zz,0,00,READY",
        "1,008,0,00,READY",
        "1,1008,x,00,READY",
        "1,1008,,00,READY",
        "1,1008,0,zz,READY",
        "1,1008,0,,READY",
        "1,1008,0,00,",
        "1,1008,0,00,READY\t",
    ],
)
def test_each_malformed_keypad_field_is_discarded(raw: str) -> None:
    state = _state()
    partition = state.partition(1)
    partition.armed = True
    partition.arm_state = "armed_away"
    event = build_event("%00", raw)
    apply_event(state, event)
    assert not partition.fresh
    assert partition.armed
    assert partition.arm_state == "armed_away"
    assert program_mode_report(event, 2) is None


@settings(derandomize=True, deadline=None, max_examples=80)
@given(
    st.text(alphabet="0123456789abcdef", min_size=1, max_size=6).filter(
        lambda icon: len(icon) != 4
    )
)
def test_non_four_digit_icon_fields_never_change_partition_state(icon: str) -> None:
    state = _state()
    partition = state.partition(1)
    partition.armed = True
    partition.arm_state = "armed_away"
    event = build_event("%00", f"1,{icon},0,00,READY")
    apply_event(state, event)
    assert not partition.fresh
    assert partition.armed
    assert partition.arm_state == "armed_away"
    assert program_mode_report(event, 2) is None


def test_a_keypad_update_without_a_partition_number_is_dropped():
    state = _state()
    state.partition(1).ready = True
    # Four fields instead of five: the partition is never parsed.
    apply_event(state, build_event("%00", "1,8,0,00"))
    # And a partition field that is not a number.
    apply_event(state, build_event("%00", "x,8,0,00,READY"))
    assert state.partition(1).ready is True


def test_cid_events_that_say_nothing_about_arming_are_ignored():
    state = _state()
    # Not a number.
    apply_event(state, build_event("%03", "3xxx" + "01" + "005"))
    # A real CID code, but not one of the arm/disarm ones (110 is a fire).
    apply_event(state, build_event("%03", "1" + "110" + "01" + "005"))
    assert state.partition(1).last_user is None


def test_a_cid_event_with_an_unreadable_partition_falls_back_to_the_first():
    state = _state()
    apply_event(state, build_event("%03", "3" + "401" + "xx" + "007"))
    assert state.partition(1).last_armed_by_user == "007"


def test_a_zone_timer_dump_skips_zones_this_entry_does_not_have():
    state = _state(num_zones=2)
    # Four zones of dump for a two zone entry, plus a trailing half chunk.
    apply_event(state, build_event("%FF", "FEFF" + "0000" + "FEFF" + "FEFF" + "AB"))
    assert state.zone(1).open is True
    assert state.zone(2).open is False
    assert set(state.zones) == {1, 2}


def test_a_zone_timer_dump_with_a_corrupt_chunk_keeps_the_other_zones():
    state = _state(num_zones=2)
    apply_event(state, build_event("%FF", "zzzz" + "FEFF"))
    assert state.zone(1).open is False  # untouched, still the default
    assert state.zone(2).open is True
