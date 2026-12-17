"""Constants for the Envisalink Field Programmer integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "envisalink_field_programmer"

# tools/validate_local.py pins this against manifest.json and pyproject.toml,
# so a release bump that misses one of the three fails before the push.
VERSION: Final = "0.8.6"

# Action names. Registered once in async_setup; tools/validate_local.py pins
# services.yaml against this list.
SERVICE_SEND_KEYSTROKES: Final = "send_keystrokes"
SERVICE_TOGGLE_ZONE_BYPASS: Final = "toggle_zone_bypass"
SERVICE_PROGRAM_ZONE: Final = "program_zone"
SERVICE_SET_SYSTEM_TIMING: Final = "set_system_timing"
SERVICE_PROGRAM_FUNCTION_KEY: Final = "program_function_key"

# Config entry keys
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_PASSWORD: Final = "password"
CONF_USER_CODE: Final = "user_code"
CONF_INSTALLER_CODE: Final = "installer_code"
CONF_PANEL_MODEL: Final = "panel_model"
# Learned from a DHCP discovery, never typed. TPI exposes no identity, so this
# is the only way a lease at a new address is known to be the same Envisalink.
CONF_MAC: Final = "mac"
CONF_NUM_PARTITIONS: Final = "num_partitions"
CONF_NUM_ZONES: Final = "num_zones"
CONF_ZONE_NAMES: Final = "zone_names"
CONF_KEEPALIVE_INTERVAL: Final = "keepalive_interval"
CONF_ZONE_DOUBLING: Final = "zone_doubling"
# Options-form switches. The stored codes are never sent back to the browser,
# so a blank code field keeps the stored one and these are how it is cleared.
CONF_REMOVE_USER_CODE: Final = "remove_user_code"
CONF_REMOVE_INSTALLER_CODE: Final = "remove_installer_code"
# The collapsed section of the first setup screen.
CONF_ADVANCED: Final = "advanced"

DEFAULT_PORT: Final = 4025
# The panel this integration is hardware-tested against, and the default so a
# single-panel user never picks a model.
DEFAULT_PANEL_MODEL: Final = "vista_21ip"
DEFAULT_NUM_PARTITIONS: Final = 1
DEFAULT_NUM_ZONES: Final = 8
DEFAULT_KEEPALIVE_INTERVAL: Final = 30
# How often to re-request the %FF zone timer dump -- the only authoritative
# source of zone open/closed state over this protocol (see state_machine.py).
ZONE_TIMER_DUMP_INTERVAL: Final = 30
LOGIN_TIMEOUT: Final = 10
COMMAND_ACK_TIMEOUT: Final = 5
# How long a disconnect waits for the socket close to land before giving up.
# The Envisalink frees its single TPI slot only when it sees the close, so the
# close is awaited rather than merely requested; the bound is here so a module
# that never answers cannot hold up a Home Assistant shutdown.
CLOSE_TIMEOUT: Final = 2.0
# Measured 2026-09-05: the config flow's probe disconnected, the coordinator
# connected 4 ms later, and the module dropped that second connection during
# login. The probe therefore waits this long after its own close before
# returning, so the module has had time to see its single slot go free.
PROBE_SETTLE_DELAY: Final = 0.5
# Setup still retries its first connect once after this long, because the
# probe is not the only thing that can have just let go of the session.
SETUP_RETRY_DELAY: Final = 2.0
# Retries for a command the EVL rejects with "Receive Buffer Overrun" (it
# was still busy processing the previous command -- e.g. still clocking a
# keypress onto the keybus). Delay doubles each attempt.
COMMAND_RETRY_ATTEMPTS: Final = 3
COMMAND_RETRY_DELAY: Final = 0.25
RECONNECT_BACKOFF_MIN: Final = 5
RECONNECT_BACKOFF_MAX: Final = 300
# Failed reconnect attempts before the repair issue is raised. With the
# backoff doubling from 5 seconds that is about two and a half minutes of
# silence: long enough that it is not a reboot.
RECONNECT_FAILURES_BEFORE_ISSUE: Final = 5

# Repair issues. tools/validate_local.py pins translations/en.json against this list.
ISSUE_TPI_SESSION_BUSY: Final = "tpi_session_busy"
# Raised when a guided operation ends without the panel reporting Program
# Mode closed again, and cleared by that report or by the user's word.
ISSUE_PROGRAM_MODE_UNKNOWN: Final = "program_mode_unknown"

# ---------------------------------------------------------------------------
# TPI wire protocol -- Honeywell/Ademco Envisalink (EVL-3/EVL-4)
# ---------------------------------------------------------------------------
# Verified against a live EVL-4 and VISTA-21iP, and against the
# `pyenvisalink` library the `envisalink_new` HACS integration bundles, which
# works against this same hardware:
#
#   1. Login is plain text, not a framed command: the EVL sends the literal
#      string "Login:", the client replies with just the password (no
#      username), and the EVL replies "OK", "FAILED", or "Timed Out!".
#   2. Every message after that is framed as "%CODE,DATA$" (EVL -> client)
#      or "^CODE,DATA$" (client -> EVL), terminated by "$" -- there is no
#      checksum at all.
#   3. Keystrokes are sent one character at a time via "^03,<partition>,
#      <char>$", not bundled into multi-character frames.
#   4. Arming and disarming send the user code followed by a mode digit as
#      keystrokes, e.g. code + "2" for away, not a dedicated command code.
#      That is how a physical keypad works.
#
# The "EnvisaLink TPI Programmer's Document v1.08" PDF describes a different
# variant: hex-ASCII, checksum-framed, 3-digit numeric command codes. This
# hardware does not answer it.
LOGIN_PROMPT: Final = "Login:"
LOGIN_SUCCESS: Final = "OK"
LOGIN_FAILURE: Final = "FAILED"
LOGIN_TIMEOUT_MESSAGE: Final = "Timed Out!"

FRAME_SENTINELS: Final = "%^"
FRAME_TERMINATOR: Final = "$"

# Outbound command codes (sent as "^<code>,<data>$").
CMD_POLL: Final = "00"
CMD_CHANGE_DEFAULT_PARTITION: Final = "01"
CMD_DUMP_ZONE_TIMERS: Final = "02"
CMD_KEYPRESS: Final = "03"

# Inbound event codes (sent as "%<code>,<data>$" for panel-initiated
# updates, or "^<code>,<data>$" as an acknowledgement of a command we sent
# with that same code).
EVT_KEYPAD_UPDATE: Final = "%00"
EVT_ZONE_STATE_CHANGE: Final = "%01"
EVT_PARTITION_STATE_CHANGE: Final = "%02"
EVT_REALTIME_CID_EVENT: Final = "%03"
EVT_DEBUG_MESSAGE: Final = "%20"
EVT_ZONE_TIMER_DUMP: Final = "%FF"

# Response codes the EVL sends back as "^<code>,<response>$" after every
# command. Taken from the reference `pyenvisalink` Honeywell response table
# (verified working against this same hardware); the EVL processes exactly
# one command at a time and answers 01 if a new one arrives while the
# previous is still being processed.
RESPONSE_ACCEPTED: Final = "00"
RESPONSE_BUFFER_OVERRUN: Final = "01"
TPI_RESPONSE_CODES: Final[dict[str, str]] = {
    "00": "Command Accepted",
    "01": "Receive Buffer Overrun (command received while another is still being processed)",
    "02": "Unknown Command",
    "03": "Syntax Error (data appended to the command is incorrect)",
}

COMMAND_NAMES: Final[dict[str, str]] = {
    EVT_KEYPAD_UPDATE: "keypad_update",
    EVT_ZONE_STATE_CHANGE: "zone_state_change",
    EVT_PARTITION_STATE_CHANGE: "partition_state_change",
    EVT_REALTIME_CID_EVENT: "realtime_cid_event",
    EVT_DEBUG_MESSAGE: "debug_message",
    EVT_ZONE_TIMER_DUMP: "zone_timer_dump",
    "^00": "poll_ack",
    "^01": "change_default_partition_ack",
    "^02": "dump_zone_timers_ack",
    "^03": "keypress_ack",
    "^0C": "invalid_command_ack",
}

# Icon-LED bit flags carried in the %00 keypad update's second data field
# (a 16-bit value, sent as 4 hex digits). Order matches the real
# device's bit layout (verified against pyenvisalink's IconLED_Bitfield),
# not the EnvisaLink TPI PDF's unrelated LED-state command.
ICON_LED_BITS: Final[dict[str, int]] = {
    "alarm": 0,
    "alarm_in_memory": 1,
    "armed_away": 2,
    "ac_present": 3,
    "bypass": 4,
    "chime": 5,
    "armed_zero_entry_delay": 7,
    "alarm_fire_zone": 8,
    "system_trouble": 9,
    "ready": 12,
    "fire": 13,
    "low_battery": 14,
    "armed_stay": 15,
}

# Zone/partition/system events that mean "this partition entered installer's
# programming mode". While in this mode most commands, including disarm,
# are locked out, and getting stuck may require a physical power cycle.
# This protocol has no dedicated event for it. It shows up as CID event 627
# ("Program Mode Entry") via EVT_REALTIME_CID_EVENT, which is how the
# coordinator detects it, or as the keypad's Program Mode entry prompt, which
# is all a VISTA-21iP behind an EVL-4 showed (state_machine.py).
INSTALLERS_MODE_CID_EVENT: Final = 627
INSTALLERS_MODE_EXIT_CID_EVENT: Final = 628
# How long a guided operation waits for each report: 627 after typing the
# Program Mode entry, 628 after *99. Over the TPI a keystroke meant for a
# Program Mode prompt means something else in normal mode, so without the 627
# nothing more is sent.
PROGRAM_MODE_REPORT_TIMEOUT: Final = 10
# How long a guided zone or timing write waits, after the keys of one prompt,
# for the keypad to show the next. A VISTA-21iP behind an EVL-4 showed each
# within about a second on 2026-12-17; silence for this long stops the write.
GUIDED_PROMPT_TIMEOUT: Final = 10
# How long a keypad use that needs a partition's arm state waits for the
# panel's report after asking for it, before it refuses and says what is missing.
PARTITION_REPORT_TIMEOUT: Final = 5
# The keypad partition the guided operations type on. Program Mode governs the
# whole panel and the partition being programmed is answered as data at the
# *56/*57 PARTITION prompt; every entry tracks partition 1, so its keypad does.
PROGRAM_MODE_KEYPAD_PARTITION: Final = 1

# The *56 and *57 menus both take a partition of 1-3, whatever the panel's own
# maximum is; the commercial timing fields are selected per partition 1-8. The
# device page's pickers and the actions share these, capped by the model.
ZONE_MENU_MAX_PARTITION: Final = 3
TIMING_MAX_PARTITION: Final = 8

# CID "qualifier" digit (the first data field of a %03 event): 1 means a new
# event/opening (e.g. a disarm), 3 means a new restore/closing (e.g. an
# arm). 6 means "condition still present" and isn't a state transition.
CID_QUALIFIER_OPENING: Final = "1"
CID_QUALIFIER_CLOSING: Final = "3"

# CID event codes that represent an arm or disarm action by a user (used to
# decide whether to update last_armed_by_user/last_disarmed_by_user).
ARM_DISARM_CID_EVENTS: Final = {401, 403, 407, 408, 409, 441, 442}

# ---------------------------------------------------------------------------
# Vista field-programming ("*56" etc.) keystroke conventions
# ---------------------------------------------------------------------------
# Source: ADEMCO VISTA-21iP/VISTA-21iPSIA Programming Guide, K14488PRV3 10/12
# Rev B ("PROGRAMMING MODE COMMANDS" table and per-field sections).
#
# Program Mode opens with
#
#       <installer code> 8 0 0
#
# e.g. "4112800" with the factory-default installer code. That is what the
# keystroke guard matches on. It carries the same access as standing at the
# keypad: every data field, zone and output on the panel is editable.
#
# A Vista panel has no "*8" menu. The EnvisaLink TPI spec's generic
# "installer mode" warning describes the DSC sequence, which this family does
# not answer.
PROGRAM_MODE_SUFFIX: Final = "800"
# Exit Program Mode normally (re-enterable via installer code or the
# power-up method). Deliberately never uses *98 (the "lockout" exit), which
# can only be undone by a physical power cycle -- see the guide's own
# PROGRAMMING MODE COMMANDS table.
EXIT_PROGRAM_MODE: Final = "*99"
ENTER_ZONE_PROGRAMMING: Final = "*56"
ENTER_FUNCTION_KEY_PROGRAMMING: Final = "*57"

# ---------------------------------------------------------------------------
# DSC PowerSeries programming conventions (section-based, not *56 field menus)
# ---------------------------------------------------------------------------
# DSC opens installer programming with "*8" followed by the installer code
# (factory default 5555), navigates by 3-digit section number, and exits by
# keying out with "#". See panels/dsc.py for the full grammar and the honest
# per-model verification caveats. Kept here alongside the Vista constants so
# the two families' program-mode triggers live in one place.
DSC_PROGRAM_MODE_PREFIX: Final = "*8"
DSC_EXIT_PROGRAM_MODE: Final = "##"

ATTR_PARTITION = "partition"
ATTR_ZONE = "zone"
