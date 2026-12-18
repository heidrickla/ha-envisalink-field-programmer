"""Panel-dialect abstraction shared by every supported alarm panel family.

A panel family's field-programming grammar is data here rather than literals
in :mod:`field_programming` and :mod:`programming`, so a config entry selects
its own.

A dialect captures everything that differs between panel families:

  * how Program Mode is opened and closed: VISTA ``<code>800`` and ``*99``,
    DSC PowerSeries ``*8<code>`` and ``##``;
  * what a zone-type code means and which codes are life-safety;
  * how a validated zone or timing edit is turned into keystrokes;
  * what a sequence that opens installer programming looks like on the wire,
    which is what the safety guard in :mod:`programming` refuses by default.

A model is one concrete panel within a family, carrying its zone and
partition capacity and a :class:`Verification` level. That level says how
much of the model's data is checked against that panel's own programming
guide rather than inferred from a related panel.

Nothing in this module or any dialect talks to the panel. A dialect describes
what a field means and what keystrokes express it. Sending goes through
:func:`programming.async_send_guarded_keystrokes`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from ..keypad_prompts import Stop


class PanelFamily(StrEnum):
    """Top-level programming-language family."""

    VISTA = "vista"
    """Honeywell/Ademco VISTA -- ``*56``-style field/menu programming."""

    DSC_POWERSERIES = "dsc_powerseries"
    """DSC PowerSeries -- ``*8``-style section-based programming."""


class GuidedOp(StrEnum):
    """The guided-programming operations a dialect may or may not support.

    A dialect can support some but not all: the residential VISTA dialect
    supports all three, while the commercial VISTA and DSC dialects drive
    none.
    """

    ZONE = "zone"
    TIMING = "timing"
    FUNCTION_KEY = "function_key"


class Verification(StrEnum):
    """How much of a model's per-model programming data has been confirmed.

    This is a first-class, user-visible attribute on purpose. This project's
    entire safety posture is built on not sending unverified keystrokes to
    real fire/security hardware, so a model must be honest about how much of
    its data is actually trustworthy. The guided-programming services surface
    this level and refuse to run against anything below VERIFIED unless the
    caller explicitly acknowledges the risk.
    """

    VERIFIED = "verified"
    """Built directly from this exact panel's own programming guide, and/or
    confirmed against the real hardware. Which models hold this level is in
    the registry, with a note on each."""

    GRAMMAR_VERIFIED = "grammar_verified"
    """The Program-Mode entry/exit and zone-programming mechanism is the
    documented, stable convention for this family and is trusted, but this
    specific model's field numbers / zone-type codes have not been checked
    one-by-one against its own guide -- they are inherited from a closely
    related panel in the same family. Treat individual field numbers as
    likely-correct-but-unconfirmed."""

    PROVISIONAL = "provisional"
    """Per-model field numbers and/or zone-type codes are reconstructed from
    general family knowledge, not this model's guide. Must be verified against
    the actual programming guide (and ideally the real panel, in review-only
    mode) before being trusted on a live fire/security zone."""


VERIFICATION_LABELS: dict[Verification, str] = {
    Verification.VERIFIED: "Verified against this panel's programming guide",
    Verification.GRAMMAR_VERIFIED: (
        "Programming grammar verified; per-model field numbers inherited from a "
        "related panel and not individually confirmed"
    ),
    Verification.PROVISIONAL: (
        "Provisional -- verify every field against this panel's own programming "
        "guide before using on real hardware"
    ),
}


@dataclass(frozen=True)
class ZoneTypeDef:
    """One zone-type option, family-agnostic.

    ``code`` is the family-native value entered at the keypad (an int for
    VISTA's 1-2 digit types; DSC's 3-digit codes are also representable as
    ints, formatted to width by the dialect). ``life_safety`` drives the
    extra-loud confirmation gate for fire/CO/panic types.
    """

    code: int
    label: str
    description: str
    life_safety: bool = False


@dataclass(frozen=True)
class TimingFieldDef:
    """One editable system-timing field, for the guided timing UI/validation.

    ``key`` is the dialect-native field identifier (e.g. VISTA residential
    ``"34"`` for exit delay, or commercial ``"10"``). ``partition_specific``
    is True for fields that must be scoped to a partition before editing (the
    commercial panels' ``*09``-``*12`` are, though they are not driven). The actual keystroke translation
    and range validation live in :meth:`PanelDialect.build_timing_keystrokes`.
    """

    key: str
    label: str
    description: str
    partition_specific: bool = False


@dataclass(frozen=True)
class PanelModel:
    """Static metadata describing one concrete panel model."""

    model_id: str
    """Stable identifier stored in the config entry, e.g. ``"vista_21ip"``."""
    family: PanelFamily
    label: str
    """Human-facing name, e.g. ``"Honeywell VISTA-21iP"``."""
    max_zones: int
    max_partitions: int
    verification: Verification
    notes: str = ""
    """Short free-text caveat surfaced in the UI/logs (e.g. what to check)."""

    default_zones: int = 8
    default_partitions: int = 1

    aliases: tuple[str, ...] = field(default_factory=tuple)
    """Alternate model spellings that should resolve to this entry."""

    dialect_id: str | None = None
    """Which dialect drives this model. ``None`` means "use the family's
    default dialect." Set explicitly when a model in a family needs a distinct
    dialect -- e.g. the commercial VISTA-128BP/250BP use ``"vista_commercial"``
    (``<code>8000`` entry, ``#93`` zones, ``*09``-``*12`` timing) rather than the
    residential VISTA dialect, even though both are in the VISTA family."""


@runtime_checkable
class PanelDialect(Protocol):
    """Everything family-specific about turning intent into keystrokes.

    One dialect instance serves every model in its family; per-model
    differences (capacity, verification) live on :class:`PanelModel`, which is
    passed in where it matters (e.g. capacity validation).
    """

    family: PanelFamily

    supported_guided_ops: frozenset[GuidedOp]
    """Which guided-programming operations this dialect actually drives.

    The three services (``program_zone`` -> ZONE, ``set_system_timing`` ->
    TIMING, ``program_function_key`` -> FUNCTION_KEY) each check membership
    here and refuse operations not in the set. VISTA residential supports all
    three; the commercial VISTA dialect supports none (its ``#93`` zone flow is
    too conditional to drive blind, and its ``*09``-``*12`` timing builder is
    kept as reference until confirmed on a panel); DSC supports none
    (positional whole-section programming + a Honeywell-only transport)."""

    guided_field_programming_note: str
    """Human-facing explanation shown when a guided operation is unavailable
    for the selected model."""

    def zone_types(self) -> dict[int, ZoneTypeDef]:
        """Return the code -> :class:`ZoneTypeDef` table for this family."""

    def life_safety_zone_codes(self) -> frozenset[int]:
        """Zone-type codes that detect fire/CO (extra confirmation gate)."""

    def program_mode_entry(self, installer_code: str) -> str:
        """The keystrokes that open Program Mode; the wrapper starts with them."""

    def program_mode_wrapper(self, installer_code: str, action_keystrokes: str) -> str:
        """Wrap in-Program-Mode keystrokes with this family's entry + exit."""

    def opens_program_mode(self, keys: str, installer_code: str | None) -> bool:
        """True if ``keys`` would open installer Program Mode on this family.

        Used by the safety guard to refuse such sequences unless explicitly
        acknowledged. Must be conservative: prefer a false positive (an
        over-cautious refusal) to letting an installer-mode sequence through.
        """

    def timing_fields(self) -> dict[str, TimingFieldDef]:
        """Editable system-timing fields, keyed by dialect-native field id.

        Empty if this dialect doesn't support guided timing (GuidedOp.TIMING
        not in :attr:`supported_guided_ops`)."""

    def build_timing_keystrokes(
        self, field_key: str, value: int, partition: int
    ) -> str:
        """Translate a timing-field edit into in-Program-Mode keystrokes.

        ``partition`` is used only for ``partition_specific`` fields; dialects
        with system-wide timing ignore it. Raises ``ValueError`` for an unknown
        field or out-of-range value; raises ``NotImplementedError`` if this
        dialect doesn't support guided timing at all."""

    def timing_stops(
        self, field_key: str, value: int, partition: int, model_id: str
    ) -> list[Stop]:
        """The prompts a timing-field edit answers on ``model_id``, from the entry prompt on.

        What the guided timing operation types, one prompt at a time; see
        :mod:`keypad_prompts`. Raises ``ValueError`` for an unknown field or an
        out-of-range value, and ``NotImplementedError`` where guided timing is
        not driven."""
