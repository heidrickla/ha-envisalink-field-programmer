"""The guided field-programming operations, and the actions that expose them.

Every operation here always opens Program Mode (installer code + 800), so
unlike the general-purpose ``send_keystrokes`` action, there is no "safe by
default" path -- a confirmation is required for every write. Setting a zone to
(or off of) a fire/CO zone type additionally requires a life-safety
confirmation, since the TPI protocol cannot read back a zone's current type
before overwriting it (see field_programming.py).

The three ``async_program_*`` coroutines below are the operations themselves,
and the only place the guards live. The actions in this module and the buttons
on the panel device (button.py) are two front ends onto the same three
coroutines: an automation calls the action with its values in the call, and a
person on the device page sets the config entities and presses the button. A
guard added here therefore applies to both, which is why the buttons build no
keystrokes of their own.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import (
    CONF_ZONE_DOUBLING,
    DOMAIN,
    GUIDED_PROMPT_TIMEOUT,
    PROGRAM_MODE_KEYPAD_PARTITION,
    PROGRAM_MODE_REPORT_TIMEOUT,
    SERVICE_PROGRAM_FUNCTION_KEY,
    SERVICE_PROGRAM_ZONE,
    SERVICE_SET_SYSTEM_TIMING,
    TIMING_MAX_PARTITION,
    ZONE_MENU_MAX_PARTITION,
)
from .coordinator import HeldKeypad, VistaConsoleCoordinator
from .entity import programming_entity_display_name
from .field_programming import (
    LIFE_SAFETY_ZONE_TYPE_CODES,
    ZONE_TYPES,
    AutoStayNotDriven,
    FunctionKeyAction,
    FunctionKeyLetter,
    HardwireType,
    ResponseTime,
    ZoneConnection,
    ZoneDoubling,
    ZoneProgram,
    ZoneRefused,
    build_function_key_keystrokes,
    zone_program_stops,
)
from .keypad_prompts import (
    KeypadDisplay,
    PromptNotSeen,
    Stop,
    stop_keys,
    walk_prompts,
)
from .models import KeypadUse
from .panels import GuidedOp, Verification, get_zone_layout
from .programming import (
    KeystrokeGuardError,
    get_loaded_coordinator,
    keystrokes_not_accepted_as_error,
    validate_keystrokes,
)

_LOGGER = logging.getLogger(__name__)

ATTR_ENTRY_ID = "entry_id"
ATTR_CONFIRM = "confirm"
ATTR_CONFIRM_LIFE_SAFETY = "confirm_life_safety"
ATTR_CONFIRM_UNVERIFIED_MODEL = "confirm_unverified_model"
ATTR_ZONE_NUMBER = "zone_number"
ATTR_ZONE_TYPE = "zone_type"
ATTR_PARTITION = "partition"
ATTR_REPORT_ENABLED = "report_enabled"
ATTR_HARDWIRE_TYPE = "hardwire_type"
ATTR_RESPONSE_TIME = "response_time"
ATTR_ZONE_CONNECTION = "zone_connection"
ATTR_FIELD = "field"
ATTR_VALUE = "value"
ATTR_KEY = "key"
ATTR_ACTION = "action"

PROGRAM_ZONE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_ZONE_NUMBER): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=64)
        ),
        vol.Required(ATTR_ZONE_TYPE): vol.All(vol.Coerce(int), vol.In(ZONE_TYPES)),
        vol.Required(ATTR_PARTITION): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
        vol.Optional(ATTR_REPORT_ENABLED, default=True): cv.boolean,
        vol.Optional(
            ATTR_HARDWIRE_TYPE, default=HardwireType.END_OF_LINE.value
        ): vol.In([t.value for t in HardwireType]),
        vol.Optional(ATTR_RESPONSE_TIME, default=ResponseTime.MS_350.value): vol.In(
            [t.value for t in ResponseTime]
        ),
        # No default: for an expansion zone it is the caller's statement of
        # how the zone is connected now, which nothing here can check.
        vol.Optional(ATTR_ZONE_CONNECTION): vol.In([c.value for c in ZoneConnection]),
        vol.Required(ATTR_CONFIRM): vol.All(cv.boolean, vol.Equal(True)),
        vol.Optional(ATTR_CONFIRM_LIFE_SAFETY, default=False): cv.boolean,
        vol.Optional(ATTR_CONFIRM_UNVERIFIED_MODEL, default=False): cv.boolean,
    }
)

# The valid timing field ids and value ranges differ by dialect (residential
# *34/*35/*36/*84 vs. commercial *09-*12), so ``field`` is a plain string here
# and is validated at runtime against the selected model's dialect. ``partition``
# matters only for dialects with partition-specific timing, and no driven
# dialect has it.
SET_SYSTEM_TIMING_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_FIELD): cv.string,
        vol.Required(ATTR_VALUE): vol.Coerce(int),
        vol.Optional(ATTR_PARTITION, default=1): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=8)
        ),
        vol.Required(ATTR_CONFIRM): vol.All(cv.boolean, vol.Equal(True)),
        vol.Optional(ATTR_CONFIRM_UNVERIFIED_MODEL, default=False): cv.boolean,
    }
)

PROGRAM_FUNCTION_KEY_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_KEY): vol.In([k.value for k in FunctionKeyLetter]),
        vol.Required(ATTR_PARTITION): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
        vol.Required(ATTR_ACTION): vol.All(
            vol.Coerce(int), vol.In([a.value for a in FunctionKeyAction])
        ),
        vol.Required(ATTR_CONFIRM): vol.All(cv.boolean, vol.Equal(True)),
        vol.Optional(ATTR_CONFIRM_UNVERIFIED_MODEL, default=False): cv.boolean,
    }
)


def _require_installer_code(coordinator: VistaConsoleCoordinator) -> str:
    if not coordinator.installer_code:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_installer_code",
        )
    return coordinator.installer_code


def _require_guided_support(coordinator: VistaConsoleCoordinator, op: GuidedOp) -> None:
    """Refuse a guided operation the selected model's dialect doesn't drive.

    Each dialect declares which of ZONE / TIMING / FUNCTION_KEY it supports.
    E.g. the commercial VISTA and DSC support none (the commercial #93 zone menu
    is not driven blind, its timing builder is reference until confirmed on a
    panel, and DSC is positional whole-section programming + a Honeywell-only
    transport). Refuse loudly rather than build meaningless (and
    potentially destructive) keystrokes.
    """
    if op not in coordinator.dialect.supported_guided_ops:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="guided_op_unsupported",
            translation_placeholders={
                "operation": op.value,
                "model": coordinator.panel_model.label,
                "note": coordinator.dialect.guided_field_programming_note,
            },
        )


def _require_verified_or_ack(
    coordinator: VistaConsoleCoordinator, confirm_unverified: bool
) -> None:
    """Gate non-VERIFIED models behind an explicit acknowledgment.

    The residential VISTA models are built from their own programming guides.
    The commercial VISTA and the DSC field data is inherited or provisional
    (see panels/), so field programming against those must be explicitly
    acknowledged -- keystrokes that are wrong for the actual panel can disable
    a fire zone or lock up the panel, and there's no read-back over TPI to
    catch it.
    """
    model = coordinator.panel_model
    if model.verification == Verification.VERIFIED:
        return
    if not confirm_unverified:
        raise KeystrokeGuardError(
            translation_domain=DOMAIN,
            translation_key="unverified_model",
            translation_placeholders={
                "model": model.label,
                "verification": model.verification.value,
                "notes": model.notes,
                "switch": programming_entity_display_name(
                    coordinator.hass,
                    coordinator.entry.entry_id,
                    "program_confirm_unverified_model",
                ),
            },
        )


async def _send_program_mode_sequence(
    coordinator: VistaConsoleCoordinator,
    action: str | Sequence[Stop],
    *,
    op: GuidedOp,
    confirm_unverified: bool,
) -> None:
    """Open Program Mode, do ``action`` and leave with *99.

    ``action`` is either keys typed in one go (the function key menu, passed on
    a panel 2026-12-13) or the stops of a prompt-driven write.
    """
    action_keystrokes = action if isinstance(action, str) else stop_keys(action)
    stops = None if isinstance(action, str) else action
    _require_guided_support(coordinator, op)
    _require_verified_or_ack(coordinator, confirm_unverified)
    installer_code = _require_installer_code(coordinator)
    entry_keys = coordinator.dialect.program_mode_entry(installer_code)
    full_sequence = coordinator.dialect.program_mode_wrapper(
        installer_code, action_keystrokes
    )
    # allow_installer_mode=True: every one of these operations always opens
    # Program Mode by design, gated on the caller's own confirmation instead of
    # the generic send_keystrokes confirmation flag. The whole sequence passes
    # the dialect's guard before its first key goes out.
    validate_keystrokes(
        full_sequence,
        allow_installer_mode=True,
        dialect=coordinator.dialect,
        allow_function_key=op is GuidedOp.FUNCTION_KEY,
    )
    with keystrokes_not_accepted_as_error():
        async with coordinator.async_keypad(
            PROGRAM_MODE_KEYPAD_PARTITION, KeypadUse.PROGRAMMING
        ) as keypad:
            keypad.entry_length = len(entry_keys)
            rest = full_sequence[len(entry_keys) :]
            if stops is None:
                await _type_in_program_mode(coordinator, keypad, entry_keys, rest)
            else:
                await _type_in_program_mode(
                    coordinator,
                    keypad,
                    entry_keys,
                    rest[len(action_keystrokes) :],
                    stops,
                )


def _require_partition_on_panel(
    coordinator: VistaConsoleCoordinator, partition: int, menu_max: int
) -> None:
    """Refuse a programmed partition the panel model does not have.

    The same bound the device page's partition pickers offer: the menu's own
    maximum, capped by the model's partition count.
    """
    count = min(menu_max, coordinator.panel_model.max_partitions)
    if not 1 <= partition <= count:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="partition_not_on_panel",
            translation_placeholders={
                "partition": str(partition),
                "count": str(count),
                "model": coordinator.panel_model.label,
            },
        )


async def _type_in_program_mode(
    coordinator: VistaConsoleCoordinator,
    keypad: HeldKeypad,
    entry_keys: str,
    rest: str,
    stops: Sequence[Stop] | None = None,
) -> None:
    """Type the entry, wait for the panel's 627, type the rest, wait for its 628.

    With ``stops``, the write between the two answers each prompt only once
    the keypad shows it, and ``rest`` is the exit alone. The coordinator's gate
    checks each key at its write: the entry against the doubt its first key
    raised, and the rest against the open state the panel reported for this
    entry.
    """
    await keypad(entry_keys)
    if not await coordinator.async_wait_for_program_mode(
        True, PROGRAM_MODE_REPORT_TIMEOUT
    ):
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="program_mode_not_confirmed",
            translation_placeholders={"seconds": str(PROGRAM_MODE_REPORT_TIMEOUT)},
        )
    keypad.program_mode_opened()
    if stops is not None:
        with coordinator.watch_program_mode_displays() as displays:
            await _walk_prompts(stops, keypad, displays.next)
    await keypad(rest)
    if not await coordinator.async_wait_for_program_mode(
        False, PROGRAM_MODE_REPORT_TIMEOUT
    ):
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="program_mode_exit_not_confirmed",
            translation_placeholders={"seconds": str(PROGRAM_MODE_REPORT_TIMEOUT)},
        )


async def _walk_prompts(
    stops: Sequence[Stop],
    keypad: HeldKeypad,
    next_display: Callable[[float], Awaitable[KeypadDisplay | None]],
) -> None:
    """Answer each prompt once the keypad shows it, or stop with nothing more typed.

    A stop leaves Program Mode open with no owner, so the keypad's release
    puts it in doubt and raises the repair issue.
    """
    try:
        await walk_prompts(stops, keypad, next_display, timeout=GUIDED_PROMPT_TIMEOUT)
    except PromptNotSeen as err:
        seen = err.seen.text() if err.seen is not None else ""
        _LOGGER.warning(
            "Guided write stopped: expected the %s prompt, the keypad showed %r",
            err.expected,
            seen,
        )
        if err.timed_out:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="guided_prompt_timeout",
                translation_placeholders={
                    "expected": err.expected,
                    "seen": seen,
                    "seconds": str(GUIDED_PROMPT_TIMEOUT),
                },
            ) from err
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="guided_prompt_mismatch",
            translation_placeholders={"expected": err.expected, "seen": seen},
        ) from err


def zone_doubling_option(coordinator: VistaConsoleCoordinator) -> ZoneDoubling:
    """The entry's stated zone doubling; anything unrecognised is unstated."""
    stored = coordinator.entry.options.get(CONF_ZONE_DOUBLING)
    try:
        return ZoneDoubling(str(stored))
    except ValueError:
        return ZoneDoubling.NOT_STATED


async def async_program_zone(
    coordinator: VistaConsoleCoordinator,
    *,
    zone_number: int,
    zone_type: int,
    partition: int,
    report_enabled: bool = True,
    hardwire_type: HardwireType = HardwireType.END_OF_LINE,
    response_time: ResponseTime = ResponseTime.MS_350,
    connection: ZoneConnection | None = None,
    confirm_life_safety: bool = False,
    confirm_unverified_model: bool = False,
) -> None:
    """Program one zone's *56 settings, guards and all."""
    _require_guided_support(coordinator, GuidedOp.ZONE)
    _require_partition_on_panel(coordinator, partition, ZONE_MENU_MAX_PARTITION)
    layout = get_zone_layout(coordinator.panel_model.model_id)
    if layout is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="guided_op_unsupported",
            translation_placeholders={
                "operation": GuidedOp.ZONE.value,
                "model": coordinator.panel_model.label,
                "note": coordinator.dialect.guided_field_programming_note,
            },
        )
    if zone_type in LIFE_SAFETY_ZONE_TYPE_CODES and not confirm_life_safety:
        raise KeystrokeGuardError(
            translation_domain=DOMAIN,
            translation_key="life_safety_zone_type",
            translation_placeholders={
                "zone_type": str(zone_type),
                "label": ZONE_TYPES[zone_type].label,
                "switch": programming_entity_display_name(
                    coordinator.hass,
                    coordinator.entry.entry_id,
                    "program_confirm_life_safety",
                ),
            },
        )
    program = ZoneProgram(
        zone_number=zone_number,
        zone_type=zone_type,
        partition=partition,
        report_enabled=report_enabled,
        hardwire_type=hardwire_type,
        response_time=response_time,
        connection=connection,
    )
    try:
        stops = zone_program_stops(program, layout, zone_doubling_option(coordinator))
    except ZoneRefused as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=err.translation_key,
            translation_placeholders=err.translation_placeholders,
        ) from err
    await _send_program_mode_sequence(
        coordinator,
        stops,
        op=GuidedOp.ZONE,
        confirm_unverified=confirm_unverified_model,
    )


async def async_set_system_timing(
    coordinator: VistaConsoleCoordinator,
    *,
    field: str,
    value: int,
    partition: int = 1,
    confirm_unverified_model: bool = False,
) -> None:
    """Edit one system-timing data field, guards and all."""
    # Guard the operation early so the error is "not available for <model>"
    # rather than an unknown-field ValueError from an empty timing table.
    _require_guided_support(coordinator, GuidedOp.TIMING)
    _require_partition_on_panel(coordinator, partition, TIMING_MAX_PARTITION)
    valid = coordinator.dialect.timing_fields()
    if field not in valid:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_timing_field",
            translation_placeholders={
                "field": field,
                "model": coordinator.panel_model.label,
                "valid": ", ".join(sorted(valid)),
            },
        )
    # The value range depends on the field and the dialect, so the schema
    # cannot check it; the builder's ValueError is the user's mistake.
    try:
        stops = coordinator.dialect.timing_stops(
            field, value, partition, coordinator.panel_model.model_id
        )
    except AutoStayNotDriven as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="auto_stay_not_on_model",
            translation_placeholders={"model": coordinator.panel_model.label},
        ) from err
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_timing_value",
            translation_placeholders={"error": str(err)},
        ) from err
    await _send_program_mode_sequence(
        coordinator,
        stops,
        op=GuidedOp.TIMING,
        confirm_unverified=confirm_unverified_model,
    )


async def async_program_function_key(
    coordinator: VistaConsoleCoordinator,
    *,
    key: FunctionKeyLetter,
    partition: int,
    action: FunctionKeyAction,
    confirm_unverified_model: bool = False,
) -> None:
    """Assign one A/B/C/D function key, guards and all."""
    _require_guided_support(coordinator, GuidedOp.FUNCTION_KEY)
    _require_partition_on_panel(coordinator, partition, ZONE_MENU_MAX_PARTITION)
    keystrokes = build_function_key_keystrokes(key, partition, action)
    await _send_program_mode_sequence(
        coordinator,
        keystrokes,
        op=GuidedOp.FUNCTION_KEY,
        confirm_unverified=confirm_unverified_model,
    )


@callback
def async_register_field_programming_services(hass: HomeAssistant) -> None:
    """Register the guided field-programming services, once, from async_setup."""

    async def _handle_program_zone(call: ServiceCall) -> None:
        coordinator = get_loaded_coordinator(hass, call.data[ATTR_ENTRY_ID])
        await async_program_zone(
            coordinator,
            zone_number=call.data[ATTR_ZONE_NUMBER],
            zone_type=call.data[ATTR_ZONE_TYPE],
            partition=call.data[ATTR_PARTITION],
            report_enabled=call.data[ATTR_REPORT_ENABLED],
            hardwire_type=HardwireType(call.data[ATTR_HARDWIRE_TYPE]),
            response_time=ResponseTime(call.data[ATTR_RESPONSE_TIME]),
            connection=(
                ZoneConnection(call.data[ATTR_ZONE_CONNECTION])
                if ATTR_ZONE_CONNECTION in call.data
                else None
            ),
            confirm_life_safety=call.data[ATTR_CONFIRM_LIFE_SAFETY],
            confirm_unverified_model=call.data[ATTR_CONFIRM_UNVERIFIED_MODEL],
        )

    async def _handle_set_system_timing(call: ServiceCall) -> None:
        coordinator = get_loaded_coordinator(hass, call.data[ATTR_ENTRY_ID])
        await async_set_system_timing(
            coordinator,
            field=call.data[ATTR_FIELD],
            value=call.data[ATTR_VALUE],
            partition=call.data[ATTR_PARTITION],
            confirm_unverified_model=call.data[ATTR_CONFIRM_UNVERIFIED_MODEL],
        )

    async def _handle_program_function_key(call: ServiceCall) -> None:
        coordinator = get_loaded_coordinator(hass, call.data[ATTR_ENTRY_ID])
        await async_program_function_key(
            coordinator,
            key=FunctionKeyLetter(call.data[ATTR_KEY]),
            partition=call.data[ATTR_PARTITION],
            action=FunctionKeyAction(call.data[ATTR_ACTION]),
            confirm_unverified_model=call.data[ATTR_CONFIRM_UNVERIFIED_MODEL],
        )

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROGRAM_ZONE,
        _handle_program_zone,
        schema=PROGRAM_ZONE_SCHEMA,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_SET_SYSTEM_TIMING,
        _handle_set_system_timing,
        schema=SET_SYSTEM_TIMING_SCHEMA,
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROGRAM_FUNCTION_KEY,
        _handle_program_function_key,
        schema=PROGRAM_FUNCTION_KEY_SCHEMA,
    )
