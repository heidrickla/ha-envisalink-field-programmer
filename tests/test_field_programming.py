"""Tests for the field-programming keystroke translation layer.

Pure logic, no HA/asyncio required. Verifies the prompts and keys built from
structured (validated) input match the *56/*57/numbered-field prompts the
VISTA-21iP showed on 2026-12-17 and the programming guide documents.
"""

from __future__ import annotations

import pytest

from tests import pure

field_programming = pure.load("field_programming")
keypad_prompts = pure.load("keypad_prompts")
stop_keys = keypad_prompts.stop_keys
LIFE_SAFETY_ZONE_TYPE_CODES = field_programming.LIFE_SAFETY_ZONE_TYPE_CODES
FunctionKeyAction = field_programming.FunctionKeyAction
FunctionKeyLetter = field_programming.FunctionKeyLetter
HardwireType = field_programming.HardwireType
ResponseTime = field_programming.ResponseTime
ProgrammingForm = field_programming.ProgrammingForm
SystemTimingField = field_programming.SystemTimingField
VISTA_10P_ZONES = field_programming.VISTA_10P_ZONES
VISTA_15P_ZONES = field_programming.VISTA_15P_ZONES
VISTA_20P_21IP_ZONES = field_programming.VISTA_20P_21IP_ZONES
ZoneConnection = field_programming.ZoneConnection
ZoneDoubling = field_programming.ZoneDoubling
ZoneProgram = field_programming.ZoneProgram
ZoneRefused = field_programming.ZoneRefused
build_function_key_keystrokes = field_programming.build_function_key_keystrokes
build_program_mode_wrapper = field_programming.build_program_mode_wrapper
build_system_timing_keystrokes = field_programming.build_system_timing_keystrokes
system_timing_stops = field_programming.system_timing_stops
zone_program_stops = field_programming.zone_program_stops


def build_zone_program_keystrokes(program, layout, doubling) -> str:
    """Every key a zone write can type, in prompt order."""
    return stop_keys(zone_program_stops(program, layout, doubling))


def test_zone_program_rejects_invalid_zone_number():
    with pytest.raises(ValueError):
        ZoneProgram(zone_number=0, zone_type=3, partition=1)
    with pytest.raises(ValueError):
        ZoneProgram(zone_number=65, zone_type=3, partition=1)


def test_zone_program_rejects_unknown_zone_type():
    with pytest.raises(ValueError):
        ZoneProgram(zone_number=1, zone_type=999, partition=1)


def test_zone_program_rejects_invalid_partition():
    with pytest.raises(ValueError):
        ZoneProgram(zone_number=1, zone_type=3, partition=4)


def test_life_safety_codes_include_fire_and_co():
    assert 9 in LIFE_SAFETY_ZONE_TYPE_CODES  # Fire
    assert 16 in LIFE_SAFETY_ZONE_TYPE_CODES  # Fire w/ verification
    assert 14 in LIFE_SAFETY_ZONE_TYPE_CODES  # CO
    assert 3 not in LIFE_SAFETY_ZONE_TYPE_CODES  # Perimeter is not life-safety


# Zone 3 type 03 (Perimeter) on partition 1 with reporting on reaches the panel
# as: * for Field?, 56, SET TO CONFIRM 0 (no *: it moves on by itself), the
# zone and *, * at the summary, zone type, partition, report code. What follows
# depends on the zone and the model.
def _prefix_21ip(zone: int) -> str:
    return f"*560{zone:02d}**03*1*01*"


def _prefix_no_partition(zone: int) -> str:
    return f"*560{zone:02d}**03*01*"


def _program(zone: int, **overrides):
    values = {
        "zone_number": zone,
        "zone_type": 3,
        "partition": 1,
        "connection": ZoneConnection.WIRED_EXPANDER,
    }
    values.update(overrides)
    return ZoneProgram(**values)


def _refusal(layout, program, doubling) -> str:
    with pytest.raises(ZoneRefused) as raised:
        build_zone_program_keystrokes(program, layout, doubling)
    return raised.value.translation_key


BOARD_1 = "1*"  # RESPONSE TIME only: zone 1 is always end-of-line
BOARD = "0*1*"  # HARDWIRE TYPE end-of-line, RESPONSE TIME 350 ms
AUX_WIRED = "2*"  # INPUT TYPE AW
DOUBLED = ""  # the base zone's wiring and response time apply
# * at the summary shown again, PROGRAM ALPHA 0 (no *: it moves on by itself),
# 00 to leave the zone menu (no *: it quits at once), then * for Field?.
END = "*000*"

# (zone, doubling not stated, doubling off, doubling on) on the 20P/21iP: the
# tail after the report code, or the refusal's translation key.
VISTA_21IP_TABLE = [
    (1, BOARD_1, BOARD_1, BOARD_1),
    (2, BOARD, BOARD, BOARD),
    (8, BOARD, BOARD, BOARD),
    (
        9,
        "zone_doubling_not_stated",
        AUX_WIRED,
        "zone_unavailable_with_doubling",
    ),
    (10, "zone_doubling_not_stated", AUX_WIRED, DOUBLED),
    (16, "zone_doubling_not_stated", AUX_WIRED, DOUBLED),
    (17, AUX_WIRED, AUX_WIRED, AUX_WIRED),
    (48, AUX_WIRED, AUX_WIRED, AUX_WIRED),
    (49, "zone_is_button", "zone_is_button", "zone_is_button"),
    (64, "zone_is_button", "zone_is_button", "zone_is_button"),
]


@pytest.mark.parametrize(("zone", "not_stated", "off", "on"), VISTA_21IP_TABLE)
def test_vista_21ip_zone_sequences_follow_zone_doubling(zone, not_stated, off, on):
    layout = VISTA_20P_21IP_ZONES
    for doubling, expected in (
        (ZoneDoubling.NOT_STATED, not_stated),
        (ZoneDoubling.OFF, off),
        (ZoneDoubling.ON, on),
    ):
        program = _program(zone)
        if expected.startswith(("zone_", "hardwire_")):
            assert _refusal(layout, program, doubling) == expected, doubling
        else:
            keys = build_zone_program_keystrokes(program, layout, doubling)
            assert keys == _prefix_21ip(zone) + expected + END, doubling


def test_a_doubled_zone_goes_from_report_code_to_program_alpha():
    # A doubled zone with zone doubling on: zone type, partition and report
    # code, then straight to PROGRAM ALPHA.
    keys = build_zone_program_keystrokes(
        _program(12, connection=None), VISTA_20P_21IP_ZONES, ZoneDoubling.ON
    )
    assert keys == "*56012**03*1*01**000*"


def test_a_board_zone_carries_its_wiring_and_response_time():
    program = _program(
        5,
        zone_type=9,
        hardwire_type=HardwireType.DOUBLE_BALANCED,
        response_time=ResponseTime.SEC_1_2,
    )
    keys = build_zone_program_keystrokes(
        program, VISTA_20P_21IP_ZONES, ZoneDoubling.OFF
    )
    assert keys == "*56005**09*1*01*4*3**000*"


def test_reporting_off_sends_00():
    program = _program(1, report_enabled=False)
    keys = build_zone_program_keystrokes(
        program, VISTA_20P_21IP_ZONES, ZoneDoubling.OFF
    )
    assert keys == "*56001**03*1*00*1**000*"


def test_the_partition_is_sent_where_the_menu_asks_for_it():
    program = _program(3, partition=2)
    keys = build_zone_program_keystrokes(
        program, VISTA_20P_21IP_ZONES, ZoneDoubling.OFF
    )
    assert keys == "*56003**03*2*01*0*1**000*"


def test_an_expansion_zone_needs_its_connection_stated():
    layout = VISTA_20P_21IP_ZONES
    assert (
        _refusal(layout, _program(20, connection=None), ZoneDoubling.OFF)
        == "zone_connection_unset"
    )
    assert (
        _refusal(
            layout, _program(20, connection=ZoneConnection.WIRELESS), ZoneDoubling.OFF
        )
        == "zone_is_wireless"
    )


def test_a_doubled_zone_ignores_the_connection():
    for connection in (None, ZoneConnection.WIRELESS):
        keys = build_zone_program_keystrokes(
            _program(10, connection=connection), VISTA_20P_21IP_ZONES, ZoneDoubling.ON
        )
        assert keys == _prefix_21ip(10) + END


def test_zone_doubling_wiring_needs_doubling_stated_on():
    layout = VISTA_20P_21IP_ZONES
    program = _program(5, hardwire_type=HardwireType.ZONE_DOUBLING)
    for doubling in (ZoneDoubling.NOT_STATED, ZoneDoubling.OFF):
        assert _refusal(layout, program, doubling) == "hardwire_zone_doubling_off"
    keys = build_zone_program_keystrokes(program, layout, ZoneDoubling.ON)
    assert keys == _prefix_21ip(5) + "3*1*" + END


def test_zone_doubling_wiring_is_not_checked_where_there_is_no_wiring_prompt():
    # Zone 1 has no HARDWIRE TYPE prompt on the 21iP, so the form's value is
    # never sent and cannot be refused.
    program = _program(1, hardwire_type=HardwireType.ZONE_DOUBLING)
    keys = build_zone_program_keystrokes(
        program, VISTA_20P_21IP_ZONES, ZoneDoubling.OFF
    )
    assert keys == _prefix_21ip(1) + BOARD_1 + END


# (zone, tail or refusal) on the 15P: no PARTITION prompt, zones 1-6, 9-34 and
# 49-56, and no zone doubling whatever the option says.
VISTA_15P_TABLE = [
    (1, BOARD_1),
    (6, BOARD),
    (7, "zone_not_on_panel"),
    (8, "zone_not_on_panel"),
    (9, AUX_WIRED),
    (12, AUX_WIRED),
    (34, AUX_WIRED),
    (35, "zone_not_on_panel"),
    (49, "zone_is_button"),
    (56, "zone_is_button"),
    (57, "zone_not_on_panel"),
]


@pytest.mark.parametrize(("zone", "expected"), VISTA_15P_TABLE)
def test_vista_15p_zone_sequences(zone, expected):
    for doubling in ZoneDoubling:
        program = _program(zone)
        if expected.startswith("zone_"):
            assert _refusal(VISTA_15P_ZONES, program, doubling) == expected
        else:
            keys = build_zone_program_keystrokes(program, VISTA_15P_ZONES, doubling)
            assert keys == _prefix_no_partition(zone) + expected + END


def test_vista_15p_has_no_zone_doubling_or_double_balanced_wiring():
    for wiring in (HardwireType.ZONE_DOUBLING, HardwireType.DOUBLE_BALANCED):
        program = _program(3, hardwire_type=wiring)
        assert (
            _refusal(VISTA_15P_ZONES, program, ZoneDoubling.ON)
            == "hardwire_type_not_on_model"
        )


# The 10P: HARDWIRE TYPE on zones 1-6 including zone 1, no PARTITION prompt,
# and expansion zones 9-24 that are wireless only.
VISTA_10P_TABLE = [
    (1, BOARD),
    (6, BOARD),
    (7, "zone_not_on_panel"),
    (9, "zone_is_wireless"),
    (24, "zone_is_wireless"),
    (25, "zone_not_on_panel"),
    (49, "zone_is_button"),
]


@pytest.mark.parametrize(("zone", "expected"), VISTA_10P_TABLE)
def test_vista_10p_zone_sequences(zone, expected):
    program = _program(zone)
    if expected.startswith("zone_"):
        assert _refusal(VISTA_10P_ZONES, program, ZoneDoubling.OFF) == expected
    else:
        keys = build_zone_program_keystrokes(program, VISTA_10P_ZONES, ZoneDoubling.OFF)
        assert keys == _prefix_no_partition(zone) + expected + END


def test_a_refusal_names_the_zone_and_the_model_s_zones():
    with pytest.raises(ZoneRefused) as raised:
        build_zone_program_keystrokes(_program(7), VISTA_15P_ZONES, ZoneDoubling.OFF)
    assert raised.value.translation_placeholders == {
        "zone": "7",
        "zones": "1-6, 9-34, 49-56",
    }


def test_the_form_spends_the_zone_connection_with_the_confirmations():
    form = ProgrammingForm(zone_connection=ZoneConnection.WIRED_EXPANDER, confirm=True)
    form.clear_confirmations()
    assert form.zone_connection is None
    assert form.confirm is False


def test_build_system_timing_exit_delay_in_range():
    assert build_system_timing_keystrokes(SystemTimingField.EXIT_DELAY, 45) == "*3445*"


def test_build_system_timing_exit_delay_special_value():
    assert build_system_timing_keystrokes(SystemTimingField.EXIT_DELAY, 97) == "*3497*"


def test_build_system_timing_exit_delay_out_of_range_rejected():
    with pytest.raises(ValueError):
        build_system_timing_keystrokes(SystemTimingField.EXIT_DELAY, 200)


def test_build_system_timing_entry_delay_allows_extended_specials():
    assert (
        build_system_timing_keystrokes(SystemTimingField.ENTRY_DELAY_1, 99) == "*3599*"
    )


def test_build_system_timing_auto_stay_arm_valid_values():
    for value in (0, 1, 2, 3):
        assert build_system_timing_keystrokes(
            SystemTimingField.AUTO_STAY_ARM, value
        ) == (f"*84{value}*")


def test_build_system_timing_auto_stay_arm_rejects_invalid():
    with pytest.raises(ValueError):
        build_system_timing_keystrokes(SystemTimingField.AUTO_STAY_ARM, 9)


def _labels(stops) -> list[str]:
    return [stop.describe() for stop in stops]


def test_a_zone_write_answers_each_prompt_the_21ip_showed():
    # Zone 2 as Lewis walked it on 2026-12-17: the summary shows twice.
    stops = zone_program_stops(_program(2), VISTA_20P_21IP_ZONES, ZoneDoubling.OFF)
    assert _labels(stops) == [
        "Installer Code",
        "Field?",
        "Set to Confirm?",
        "Enter Zn Num.",
        "Enter Zn Num. 02",
        "Zn ZT summary for zone 02",
        "02 Zone Type",
        "02 Zone Type 03",
        "02 Partition",
        "02 Partition 1",
        "02 Report Code",
        "02 Report Code 01",
        "02 Hardwire Type",
        "02 Hardwire Type 0",
        "02 Resp Time",
        "02 Resp Time 1",
        "Zn ZT summary for zone 02",
        "Program Alpha?",
        "Enter Zn Num.",
        "Enter * or #",
        "Field?",
    ]
    # Only the * that accepts an answer may be skipped.
    assert [s.describe() for s in stops if s.accepts] == [
        "Enter Zn Num. 02",
        "02 Zone Type 03",
        "02 Partition 1",
        "02 Report Code 01",
        "02 Hardwire Type 0",
        "02 Resp Time 1",
    ]


def test_the_prompts_match_the_captured_displays():
    display = keypad_prompts.KeypadDisplay
    fp = field_programming
    cases = [
        (fp.INSTALLER_CODE_PROMPT, "Installer Code                20", "20"),
        (fp.FIELD_PROMPT, "Field?                          ", ""),
        (fp.FIELD_PROMPT, "Field?                         3", "3"),
        (fp.SET_TO_CONFIRM_PROMPT, "Set to Confirm? 0=No,1=Yes     0", "0"),
        (fp.ENTER_ZONE_PROMPT, "Enter Zn Num.   (00=Quit)     02", "02"),
        (fp.ENTER_STAR_OR_HASH_PROMPT, "Enter * or #                    ", ""),
        (fp.zone_summary_prompt(2), "Zn ZT P RC HW:RT02 01 1 10 ZD:1 ", ""),
        (fp.zone_summary_prompt(17), "Zn ZT P RC IN:AD17 03 1 10 AW:08", ""),
        (fp.zone_type_prompt(2), "02 Zone Type    Entry/Exit 1  01", "01"),
        (fp.zone_partition_prompt(2), "02 Partition                   1", "1"),
        (fp.report_code_prompt(2), "02 Report Code  1st 01 2nd 00 10", "01"),
        (fp.hardwire_type_prompt(2), "02 Hardwire TypeZone Doubled   3", "3"),
        (fp.response_time_prompt(2), "02 Resp Time                   1", "1"),
        (fp.PROGRAM_ALPHA_PROMPT, "Program Alpha?  0=No,1=Yes     0", "0"),
        (
            fp.TIMING_PROMPTS[SystemTimingField.ENTRY_DELAY_1],
            "Entry 1 Dly 1 2               06",
            "06",
        ),
        (
            fp.TIMING_PROMPTS[SystemTimingField.ENTRY_DELAY_1],
            "Entry 1 Dly 1 2                 ",
            "",
        ),
        (
            fp.TIMING_PROMPTS[SystemTimingField.EXIT_DELAY],
            "Exit Delay 1 2                34",
            "34",
        ),
    ]
    for prompt, alpha, value in cases:
        assert prompt.shown(display("00", alpha)) == value, alpha
    # A summary for another zone, or another zone's prompt, is not this one.
    assert (
        fp.zone_summary_prompt(2).shown(
            display("01", "Zn ZT P RC HW:RT01 07 1 10 EL:1 ")
        )
        is None
    )
    assert (
        fp.zone_type_prompt(3).shown(display("01", "02 Zone Type    Entry/Exit 1  01"))
        is None
    )
    assert fp.FIELD_PROMPT.shown(display("00", "CUSTOM? 00")) is None


def test_a_delay_write_sets_partition_1_and_leaves_partition_2():
    stops = system_timing_stops(SystemTimingField.ENTRY_DELAY_1, 60)
    assert stop_keys(stops) == "*3560*"
    assert _labels(stops) == [
        "Installer Code",
        "Field?",
        "Entry 1 Dly 1 2",
        "Entry 1 Dly 1 2 06",
        "Entry 1 Dly 1 2 00",
        "Field?",
    ]
    assert stop_keys(stops) == build_system_timing_keystrokes(
        SystemTimingField.ENTRY_DELAY_1, 60
    )


def test_auto_stay_arm_stops_at_the_next_field_with_a_star():
    # *84 takes one digit and the panel moves on to the next field by itself;
    # the only key typed there is the "*" back to Field?.
    stops = system_timing_stops(
        SystemTimingField.AUTO_STAY_ARM,
        2,
        after_auto_stay=field_programming.CROSS_ZONE_TIMER_PROMPT,
    )
    assert _labels(stops) == [
        "Installer Code",
        "Field?",
        "Auto Stay Opt",
        "Cross Zn Timer",
        "Field?",
    ]
    assert [stop.keys for stop in stops] == ["*", "84", "2", "*", ""]
    assert stop_keys(stops) == build_system_timing_keystrokes(
        SystemTimingField.AUTO_STAY_ARM, 2
    )


def test_auto_stay_arm_without_a_known_next_field_is_refused():
    with pytest.raises(field_programming.AutoStayNotDriven):
        system_timing_stops(SystemTimingField.AUTO_STAY_ARM, 1)
    # The range is checked first, so a bad value says so on every model.
    with pytest.raises(ValueError, match="0, 1, 2, or 3") as raised:
        system_timing_stops(SystemTimingField.AUTO_STAY_ARM, 9)
    assert not isinstance(raised.value, field_programming.AutoStayNotDriven)
    with pytest.raises(ValueError):
        system_timing_stops(SystemTimingField.EXIT_DELAY, 200)


def test_the_auto_stay_prompts_read_the_captured_displays():
    auto_stay = field_programming.TIMING_PROMPTS[SystemTimingField.AUTO_STAY_ARM]
    cross_zone = field_programming.CROSS_ZONE_TIMER_PROMPT
    display = keypad_prompts.KeypadDisplay
    assert auto_stay.shown(display("84", f"{'Auto Stay Opt':<30}84")) == "84"
    assert auto_stay.shown(display("00", f"{'Auto Stay Opt':<30}00")) == "00"
    assert auto_stay.shown(display("FF", "Auto Stay Opt")) == ""
    assert cross_zone.shown(display("85", f"{'Cross Zn Timer':<30}85")) == "85"
    assert cross_zone.shown(display("FF", "Field?")) is None


def test_build_function_key_keystrokes():
    keys = build_function_key_keystrokes(
        FunctionKeyLetter.A, partition=1, action=FunctionKeyAction.ARM_AWAY
    )
    assert keys == "*57A*1*03*0*"


def test_build_function_key_keystrokes_rejects_bad_partition():
    with pytest.raises(ValueError):
        build_function_key_keystrokes(
            FunctionKeyLetter.B, partition=9, action=FunctionKeyAction.ARM_STAY
        )


def test_build_program_mode_wrapper_uses_normal_exit_never_lockout():
    wrapped = build_program_mode_wrapper("4112", "*56...")
    assert wrapped == "4112800*56...*99"
    assert "*98" not in wrapped
