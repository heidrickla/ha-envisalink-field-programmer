"""DSC PowerSeries family dialect.

DSC programming is section-based, not ``*56`` field menus:

  * Installer programming opens with ``*8`` followed by the installer code,
    factory default ``5555``.
  * A 3-digit section number selects a section, whose data is then entered
    positionally.
  * ``#`` backs out of a section. Keying out to the top and pressing ``#``
    again exits programming, represented here as ``##``.

Zone definitions live in sections 001 to 008, each holding eight zones entered
as fixed-width codes back to back. Partition timers live in section 005. A
zone-definition section is positional: all eight zones are re-keyed in order,
and TPI offers no read-back to preserve the ones not being changed. This
dialect therefore exposes no VISTA-shaped per-zone guided programming. Sending
a block blind overwrites the other seven zones, which on a fire zone is the
mistake the guard exists to prevent.

What this dialect provides:

  * Program-Mode entry and exit wrapping, so the safety guard refuses
    ``*8<code>`` by default, the DSC analogue of VISTA's ``<code>800``;
  * a DSC zone-type reference table.

The section grammar and the zone-definition code table below were checked
against DSC installation manuals on 2026-07-05: the PC1616/PC1832/PC1864 v4.6
guide, which is the source of the code table, the PC1555MX manual, and the
PC5020/Power864 manual. All three use the same ``[*][8][code]`` entry,
``[001]``-``[004]`` zone-definition sections and ``[005]`` partition timing.
Per-model capacities are guide-confirmed where each
:class:`~.base.PanelModel` says so. Two rest on general knowledge instead:
PC5010/Power832, whose obtained PDF is a scanned image, and PC1555.

Every DSC model is :class:`~.base.Verification.PROVISIONAL`. This dialect
drives no guided programming, so there is no keystroke path to verify, and
:mod:`client` speaks Honeywell TPI framing, so DSC arm, disarm and zone state
need a transport of their own. The code table here is reference, not a
keystroke source.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import (
    GuidedOp,
    PanelFamily,
    PanelModel,
    TimingFieldDef,
    Verification,
    ZoneTypeDef,
)

if TYPE_CHECKING:
    from ..keypad_prompts import Stop

DSC_PROGRAM_MODE_PREFIX = "*8"
DSC_EXIT_PROGRAM_MODE = "##"

# DSC PowerSeries zone-definition ("zone type") reference, taken from the
# PC1616/PC1832/PC1864 v4.6 Installation Guide sections [001]-[004] (verified
# 2026-07-05; the PC1555MX and PC5020/Power864 guides use the same grammar and
# core codes). Reference/inventory only -- this integration does not drive DSC
# zone programming (see the module docstring), so nothing here builds keystrokes.
_DSC_ZONE_TYPES: dict[int, ZoneTypeDef] = {
    0: ZoneTypeDef(0, "Null (unused)", "Zone disabled / not monitored."),
    1: ZoneTypeDef(1, "Delay 1", "Entry/exit door; follows Entry Delay 1 when armed."),
    2: ZoneTypeDef(2, "Delay 2", "Entry/exit door; follows the longer Entry Delay 2."),
    3: ZoneTypeDef(3, "Instant", "Perimeter door/window; instant alarm when armed."),
    4: ZoneTypeDef(
        4, "Interior", "Interior follower; delayed only if an entry door tripped first."
    ),
    5: ZoneTypeDef(
        5, "Interior Stay/Away", "Interior zone auto-bypassed when armed in Stay mode."
    ),
    6: ZoneTypeDef(
        6, "Delay Stay/Away", "Delay-1 zone auto-bypassed when armed in Stay mode."
    ),
    7: ZoneTypeDef(
        7,
        "Delayed 24-Hour Fire",
        "Hardwired smoke/heat detector; instant audible alarm, communication "
        "delayed 30s. Always active. Life safety.",
        life_safety=True,
    ),
    8: ZoneTypeDef(
        8,
        "Standard 24-Hour Fire",
        "Hardwired smoke/heat detector; instant alarm and communication. Always "
        "active. Life safety.",
        life_safety=True,
    ),
    9: ZoneTypeDef(
        9,
        "24-Hour Supervision",
        "Instant alarm/communication; does not sound the bell or keypad buzzer.",
    ),
    10: ZoneTypeDef(
        10, "24-Hour Supervisory Buzzer", "Instant alarm; sounds the keypad buzzer."
    ),
    11: ZoneTypeDef(
        11, "24-Hour Burglary", "Always-armed burglary zone; audible alarm."
    ),
    16: ZoneTypeDef(
        16, "24-Hour Panic", "Hold-up/panic zone; reports to the monitoring station."
    ),
    41: ZoneTypeDef(
        41,
        "24-Hour Carbon Monoxide (hardwired)",
        "Hardwired CO detector with distinct bell cadence. Life safety.",
        life_safety=True,
    ),
    81: ZoneTypeDef(
        81,
        "24-Hour Carbon Monoxide (wireless)",
        "Wireless CO detector with distinct bell cadence. Life safety.",
        life_safety=True,
    ),
}

_DSC_LIFE_SAFETY_CODES = frozenset(
    code for code, zt in _DSC_ZONE_TYPES.items() if zt.life_safety
)


class DscPowerSeriesDialect:
    """Shared dialect for every DSC PowerSeries model."""

    family = PanelFamily.DSC_POWERSERIES
    supported_guided_ops: frozenset[GuidedOp] = frozenset()  # none driven for DSC yet
    guided_field_programming_note = (
        "DSC PowerSeries uses positional, whole-section zone programming rather "
        "than VISTA's per-zone *56 menu, and the current transport speaks "
        "Honeywell TPI. Model selection, the zone-type reference, the section "
        "keystroke builders (see build_*), and the installer-mode safety guard "
        "are available; no guided operation is wired to send to a DSC panel yet "
        "(that needs a DSC transport). Verify any DSC programming against the "
        "panel's manual."
    )

    def zone_types(self) -> dict[int, ZoneTypeDef]:
        return _DSC_ZONE_TYPES

    def life_safety_zone_codes(self) -> frozenset[int]:
        return _DSC_LIFE_SAFETY_CODES

    def timing_fields(self) -> dict[str, TimingFieldDef]:
        # No guided timing is driven for DSC (no transport); the section [005]
        # timing builder exists as a pure function (see build_dsc_partition_timing).
        return {}

    def build_timing_keystrokes(
        self, field_key: str, value: int, partition: int
    ) -> str:
        raise NotImplementedError(
            "DSC guided timing is not driven (no DSC transport yet); use "
            "build_dsc_partition_timing() directly for the keystroke string."
        )

    def timing_stops(
        self, field_key: str, value: int, partition: int, model_id: str
    ) -> list[Stop]:
        raise NotImplementedError("DSC guided timing is not driven")

    def program_mode_entry(self, installer_code: str) -> str:
        """``*8`` + code opens DSC installer programming."""
        return f"{DSC_PROGRAM_MODE_PREFIX}{installer_code}"

    def program_mode_wrapper(self, installer_code: str, action_keystrokes: str) -> str:
        """Wrap section keystrokes: ``*8`` + code + <sections> + ``##``."""
        return f"{self.program_mode_entry(installer_code)}{action_keystrokes}{DSC_EXIT_PROGRAM_MODE}"

    def opens_program_mode(self, keys: str, installer_code: str | None) -> bool:
        """DSC opens installer programming via ``*8`` + installer code.

        Matches the exact configured code after ``*8`` or, code-agnostically,
        ``*8`` immediately followed by a 4-6 digit run.
        """
        if installer_code and f"{DSC_PROGRAM_MODE_PREFIX}{installer_code}" in keys:
            return True
        return bool(re.search(r"\*8\d{4,6}", keys))


DSC_DIALECT = DscPowerSeriesDialect()


# --- DSC section-programming keystroke builders ---------------------------
# Pure, deterministic functions that generate the inner section keystrokes.
# The *8<code>...## wrapper around them is DscPowerSeriesDialect.program_mode_
# wrapper. Built from the verified DSC PowerSeries grammar (sections [001]-[004]
# zone definitions, [005] partition timing). They are unit-tested building blocks
# and are wired to no service: the client transport speaks Honeywell TPI, so
# there is no path to send these to a DSC panel. When DSC transport is added,
# these become the keystroke source for guided DSC programming, which must be
# verified against real hardware first.

ZONES_PER_SECTION = 8  # DSC zone-definition sections hold 8 zones each


def build_dsc_zone_definitions(section: int, zone_type_codes: list[int]) -> str:
    """Build a DSC zone-definition section ([001]-[008]) keystroke string.

    DSC zone definitions are positional: section [001] holds zones 1-8,
    [002] holds 9-16, and so on, each zone a 2-digit type code keyed
    back-to-back. You must supply all 8 codes for the block (there is no
    per-zone edit; the whole block is rewritten), which is exactly why this is a
    reference builder gated behind the "no guided DSC" safety decision.

    Returns e.g. ``"0010103..."`` = section 001 + eight 2-digit codes.
    """
    if not 1 <= section <= 8:
        raise ValueError(f"section must be 1-8, got {section}")
    if len(zone_type_codes) != ZONES_PER_SECTION:
        raise ValueError(
            f"must supply exactly {ZONES_PER_SECTION} zone-type codes for the "
            f"positional block, got {len(zone_type_codes)}"
        )
    for code in zone_type_codes:
        if not 0 <= code <= 99:
            raise ValueError(f"zone-type code must be 0-99, got {code}")
    body = "".join(f"{code:02d}" for code in zone_type_codes)
    return f"{section:03d}{body}"


def build_dsc_partition_timing(
    partition: int, entry_delay_1: int, entry_delay_2: int, exit_delay: int
) -> str:
    """Build a DSC section [005] partition-timing keystroke string.

    After section [005] you key the 2-digit partition subsection, then Entry
    Delay 1, Entry Delay 2 and Exit Delay -- each a 3-digit value in seconds
    (valid [001]-[255]). Returns e.g. ``"005" + "01" + "030" + "045" + "060"``.
    """
    if not 1 <= partition <= 8:
        raise ValueError(f"partition must be 1-8, got {partition}")
    for name, value in (
        ("entry_delay_1", entry_delay_1),
        ("entry_delay_2", entry_delay_2),
        ("exit_delay", exit_delay),
    ):
        if not 1 <= value <= 255:
            raise ValueError(f"{name} must be 1-255 seconds, got {value}")
    return f"005{partition:02d}{entry_delay_1:03d}{entry_delay_2:03d}{exit_delay:03d}"


def _dsc(
    model_id: str,
    label: str,
    max_zones: int,
    max_partitions: int,
    notes: str,
    aliases: tuple[str, ...] = (),
) -> PanelModel:
    return PanelModel(
        model_id=model_id,
        family=PanelFamily.DSC_POWERSERIES,
        label=label,
        max_zones=max_zones,
        max_partitions=max_partitions,
        verification=Verification.PROVISIONAL,
        notes="PROVISIONAL: " + notes,
        default_zones=min(8, max_zones),
        default_partitions=1,
        aliases=aliases,
    )


# Capacities: those marked "(guide-confirmed 2026-07-05)" were read from that
# panel's own installation manual; the rest are commonly-documented maximums,
# unchecked against a per-panel manual as of 2026-09-15, and that panel's
# installation guide settles it. The whole DSC family stays PROVISIONAL
# because guided programming is disabled for it regardless (see the dialect).
DSC_MODELS: tuple[PanelModel, ...] = (
    _dsc(
        "dsc_pc1555",
        "DSC PC1555",
        32,
        2,
        "PowerSeries 6-32 zone panel (max corrected from 8 to 32, 2026-07-05, "
        "per the official 'PC1555 ... PowerSeries 6-32 Zone Control Panel' "
        "manual title); same *8 section grammar as the PC1555MX.",
        aliases=("pc1555", "1555"),
    ),
    _dsc(
        "dsc_pc1555mx",
        "DSC PC1555MX",
        32,
        2,
        "Grammar + expandable-to-32-zone capacity guide-confirmed 2026-07-05 "
        "(PC1555MX Installation Manual): [*][8][code] entry, sections "
        "[001]-[004] zone definitions, [005] timing.",
        aliases=("pc1555mx", "1555mx"),
    ),
    _dsc(
        "dsc_pc1575",
        "DSC PC1575",
        6,
        1,
        "PowerSeries 6-zone single-partition panel, guide-confirmed 2026-07-05 "
        "(official JCI PC1575 v1.0 Installation Manual): 6 zones, *8 section "
        "grammar, section 5.2 zone definitions. Corrected from 32 zones / 2 "
        "partitions.",
        aliases=("pc1575", "1575"),
    ),
    _dsc(
        "dsc_pc5010",
        "DSC PC5010 (Power832)",
        32,
        2,
        "Power832. 32 zones / 2 partitions confirmed 2026-07-05 (Power832 "
        "instruction manual); same *8 section grammar. The installer-manual "
        "PDFs found are scanned images, so the zone-definition table is taken "
        "from the newer PowerSeries guides.",
        aliases=("pc5010", "5010", "power832", "832"),
    ),
    _dsc(
        "dsc_pc5020",
        "DSC PC5020 (Power864)",
        64,
        8,
        "Power864. 64 zones / 8 partitions guide-confirmed 2026-07-05 (PC5020 "
        "manual); same *8 section grammar and [001]-[004] zone definitions.",
        aliases=("pc5020", "5020", "power864", "864"),
    ),
    _dsc(
        "dsc_pc1616",
        "DSC PC1616",
        16,
        2,
        "16 zones / 2 partitions guide-confirmed 2026-07-05 (PC1616/1832/1864 "
        "v4.6). Zone-definition reference table taken from this guide.",
        aliases=("pc1616", "1616"),
    ),
    _dsc(
        "dsc_pc1832",
        "DSC PC1832",
        32,
        4,
        "32 zones / 4 partitions guide-confirmed 2026-07-05 (PC1616/1832/1864 v4.6).",
        aliases=("pc1832", "1832"),
    ),
    _dsc(
        "dsc_pc1864",
        "DSC PC1864",
        64,
        8,
        "64 zones / 8 partitions guide-confirmed 2026-07-05 (PC1616/1832/1864 v4.6).",
        aliases=("pc1864", "1864"),
    ),
)
