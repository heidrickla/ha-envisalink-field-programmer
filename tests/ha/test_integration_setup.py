"""Setup and unload against a fake TPI server: entities, pushed events, the
failure modes, the connection-loss logging, the action refusals, diagnostics."""

from __future__ import annotations

import asyncio
import logging

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.envisalink_field_programmer.client import (
    EnvisalinkClient,
    TPICommandError,
    TPIConnectionError,
)
from custom_components.envisalink_field_programmer.const import DOMAIN
from custom_components.envisalink_field_programmer.diagnostics import (
    async_get_config_entry_diagnostics,
)
from tests.helpers import FakeEnvisalinkServer

from .conftest import entry_data, setup_entry, unload_entry

ACTIONS = (
    "send_keystrokes",
    "toggle_zone_bypass",
    "program_zone",
    "set_system_timing",
    "program_function_key",
)


def _entity_id(hass, entry: MockConfigEntry, domain: str, suffix: str) -> str:
    registry = er.async_get(hass)
    unique_id = f"{entry.entry_id}_{suffix}"
    entity_id = registry.async_get_entity_id(domain, DOMAIN, unique_id)
    assert entity_id is not None, f"no entity registered for unique_id={unique_id!r}"
    return entity_id


async def _wait_for_state(hass, entity_id: str, state: str) -> None:
    """Wait up to 5 s for a state; a fixed short sleep overran on a loaded host."""
    for _ in range(100):
        await hass.async_block_till_done()
        if hass.states.get(entity_id).state == state:
            return
        await asyncio.sleep(0.05)


def _reauth_flows(hass) -> list:
    return [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"].get("source") == SOURCE_REAUTH
    ]


async def test_entities_created_and_default_state(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4)

    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    alarm_state = hass.states.get(alarm_entity_id)
    assert alarm_state is not None
    assert alarm_state.state == "disarmed"

    zone_entity_id = _entity_id(hass, entry, "binary_sensor", "zone_1")
    zone_state = hass.states.get(zone_entity_id)
    assert zone_state is not None
    assert zone_state.state == "off"

    await unload_entry(hass, entry)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_entity_names_come_from_the_translations(hass, fake_server):
    # Names are translation keys now, so a missing entity string shows up as
    # a friendly name that is the object id rather than the text below.
    entry = await setup_entry(hass, fake_server, num_zones=2, num_partitions=1)

    def friendly(domain: str, suffix: str) -> str:
        state = hass.states.get(_entity_id(hass, entry, domain, suffix))
        assert state is not None
        name: str = state.attributes["friendly_name"]
        return name

    assert friendly("alarm_control_panel", "partition_1").endswith("Partition")
    assert friendly("binary_sensor", "zone_2").endswith("Zone 2")
    assert friendly("binary_sensor", "system_trouble").endswith("System Trouble")
    assert friendly("sensor", "partition_1_last_user").endswith("Last User")

    await unload_entry(hass, entry)


async def test_several_partitions_get_numbered_names(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=2, num_partitions=2)
    for number in (1, 2):
        alarm = hass.states.get(
            _entity_id(hass, entry, "alarm_control_panel", f"partition_{number}")
        )
        assert alarm is not None
        assert alarm.attributes["friendly_name"].endswith(f"Partition {number}")
        last_user = hass.states.get(
            _entity_id(hass, entry, "sensor", f"partition_{number}_last_user")
        )
        assert last_user is not None
        assert last_user.attributes["friendly_name"].endswith(
            f"Partition {number} Last User"
        )
    await unload_entry(hass, entry)


async def test_a_named_zone_keeps_the_users_own_text(hass, fake_server):
    entry = await setup_entry(
        hass, fake_server, num_zones=2, options={"zone_names": {"1": "Front Door"}}
    )
    named = hass.states.get(_entity_id(hass, entry, "binary_sensor", "zone_1"))
    assert named is not None
    assert named.attributes["friendly_name"].endswith("Front Door")
    await unload_entry(hass, entry)


async def test_noisy_diagnostics_are_disabled_by_default(hass, fake_server):
    # Last Event changes on every keepalive acknowledgement and the bypass
    # switches write to the panel, so neither is created enabled.
    entry = await setup_entry(hass, fake_server, num_zones=2)
    registry = er.async_get(hass)
    for domain, suffix in (("sensor", "last_event"), ("switch", "zone_1_bypass")):
        entity_id = _entity_id(hass, entry, domain, suffix)
        assert (
            registry.async_get(entity_id).disabled_by
            is er.RegistryEntryDisabler.INTEGRATION
        )
        assert hass.states.get(entity_id) is None
    # The other diagnostic sensor stays enabled.
    assert (
        hass.states.get(_entity_id(hass, entry, "sensor", "partition_1_last_user"))
        is not None
    )
    await unload_entry(hass, entry)


async def test_arm_event_updates_alarm_entity(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4)
    # Icon LED bits: armed_away (bit 2) + ac_present (bit 3) = 0xC.
    await fake_server.push("00", "1,000C,0,00,ARMED AWAY")
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()

    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    assert hass.states.get(alarm_entity_id).state == "armed_away"

    await unload_entry(hass, entry)


async def test_zone_open_event_updates_binary_sensor(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4)
    # Zone timer dump, 4 zones: zone 2's chunk (FEFF, little-endian) decodes
    # to 1 tick since last fault -- recently faulted, so considered open.
    hex_string = "0000" + "FEFF" + "0000" + "0000"
    await fake_server.push("FF", hex_string)
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()

    zone_entity_id = _entity_id(hass, entry, "binary_sensor", "zone_2")
    assert hass.states.get(zone_entity_id).state == "on"

    await unload_entry(hass, entry)


async def test_disconnect_marks_entities_unavailable_and_logs_once(
    hass, fake_server, caplog
):
    entry = await setup_entry(hass, fake_server, num_zones=4)
    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    with caplog.at_level(logging.INFO):
        await fake_server.stop()
        await _wait_for_state(hass, alarm_entity_id, "unavailable")

    assert hass.states.get(alarm_entity_id).state == "unavailable"
    lost = [r for r in caplog.records if "Lost the connection" in r.getMessage()]
    assert len(lost) == 1
    assert lost[0].levelno == logging.INFO

    await unload_entry(hass, entry)


async def test_reconnect_restores_availability_and_logs_once(
    hass, fake_server, caplog, monkeypatch
):
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.RECONNECT_BACKOFF_MIN",
        0.05,
    )
    entry = await setup_entry(hass, fake_server, num_zones=4)
    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    port = fake_server.port

    with caplog.at_level(logging.INFO):
        await fake_server.stop()
        await _wait_for_state(hass, alarm_entity_id, "unavailable")
        assert hass.states.get(alarm_entity_id).state == "unavailable"

        # The Envisalink comes back on the same port.
        replacement = FakeEnvisalinkServer(password="user")
        await replacement.start(port)
        try:
            for _ in range(40):
                await asyncio.sleep(0.05)
                await hass.async_block_till_done()
                # Available at once, unknown until the partition reports again.
                if hass.states.get(alarm_entity_id).state == "disarmed":
                    break
            assert hass.states.get(alarm_entity_id).state == "disarmed"
            reconnected = [r for r in caplog.records if "Reconnected" in r.getMessage()]
            assert len(reconnected) == 1
            await unload_entry(hass, entry)
        finally:
            await replacement.stop()


class _StallingClient:
    """A client whose connect never finishes, so it can be caught mid-login."""

    def __init__(self) -> None:
        self.connecting = asyncio.Event()
        self.cancelled_during_connect = False
        self.disconnects = 0
        self.connected = False

    async def connect(self) -> None:
        self.connecting.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Where the real client closes the socket it opened, freeing the
            # module's one slot. Recorded here so the test can prove the
            # cancellation actually landed rather than merely being asked for.
            self.cancelled_during_connect = True
            raise

    async def disconnect(self) -> None:
        self.disconnects += 1

    async def dump_zone_timers(self) -> None:
        return None


async def test_releasing_the_session_waits_out_a_reconnect_that_is_mid_login(
    hass, fake_server
):
    # The reconfigure flow releases the session so its probe can get in. A
    # reconnect caught inside client.connect() holds a socket the module counts
    # against its single slot, and that socket is not the client's yet, so
    # cancelling the task is not enough on its own: the release has to see the
    # cancellation land before the probe dials.
    entry = await setup_entry(hass, fake_server, num_zones=4)
    coordinator = entry.runtime_data
    real_client = coordinator.client
    await real_client.disconnect()

    stalling = _StallingClient()
    coordinator.client = stalling
    coordinator._backoff = 0
    # The private call is the reconnect trigger itself; going through a real
    # dropped connection would leave which client is connecting up to timing.
    coordinator._handle_disconnect(None)
    await stalling.connecting.wait()

    await coordinator.async_release_session()
    assert stalling.cancelled_during_connect is True
    assert stalling.disconnects == 1
    assert coordinator._reconnect_task is None

    coordinator.client = real_client
    await unload_entry(hass, entry)


async def test_wrong_password_starts_reauth_instead_of_crashing(hass, fake_server):
    entry = MockConfigEntry(
        domain=DOMAIN, data=entry_data(fake_server, password="wrong")
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = _reauth_flows(hass)
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"


async def test_a_login_the_module_drops_is_tried_again_before_the_entry_fails(
    hass, fake_server, monkeypatch
):
    # Measured on 2026-09-05: the config flow's probe disconnected, setup
    # connected 4 ms later, and the module dropped that connection during
    # login because it had not yet noticed its one session was free. Setup
    # makes the second attempt itself rather than failing the entry first.
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.SETUP_RETRY_DELAY",
        0.05,
    )
    fake_server.drop_logins = 1
    entry = await setup_entry(hass, fake_server, num_zones=4)
    assert entry.state is ConfigEntryState.LOADED
    assert fake_server.connections == 2
    await unload_entry(hass, entry)


async def test_a_module_that_keeps_dropping_the_login_leaves_the_entry_retrying(
    hass, fake_server, monkeypatch
):
    # The positive control for the test above: the retry is one more attempt,
    # not a loop that hides a module which is really unavailable.
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.SETUP_RETRY_DELAY",
        0.05,
    )
    fake_server.drop_logins = 5
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(fake_server, num_zones=4))
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert fake_server.connections == 2
    assert _reauth_flows(hass) == []


async def test_unreachable_envisalink_is_retried(hass, monkeypatch):
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.SETUP_RETRY_DELAY",
        0.05,
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "127.0.0.1",
            "port": 1,
            "password": "user",
            "num_partitions": 1,
            "num_zones": 4,
        },
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert _reauth_flows(hass) == []


async def test_a_long_outage_raises_a_repair_issue_and_recovery_clears_it(
    hass, fake_server, monkeypatch
):
    # The Envisalink admits one TPI client, so a held session looks exactly
    # like an unreachable host. After a few failed reconnects the repair
    # issue says so; the reconnection takes it away again.
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.RECONNECT_BACKOFF_MIN",
        0.02,
    )
    monkeypatch.setattr(
        "custom_components.envisalink_field_programmer.coordinator.RECONNECT_FAILURES_BEFORE_ISSUE",
        2,
    )
    entry = await setup_entry(hass, fake_server, num_zones=4)
    issue_id = f"tpi_session_busy_{entry.entry_id}"
    registry = ir.async_get(hass)
    port = fake_server.port

    # Every reconnection is refused, the way a held TPI session refuses one,
    # until the flag is cleared below.
    real_connect = EnvisalinkClient.connect
    refuse = {"session": True}

    async def _connect(self):
        if refuse["session"]:
            raise TPIConnectionError("another client holds the session")
        await real_connect(self)

    monkeypatch.setattr(EnvisalinkClient, "connect", _connect)
    await fake_server.stop()
    for _ in range(60):
        await asyncio.sleep(0.05)
        await hass.async_block_till_done()
        if registry.async_get_issue(DOMAIN, issue_id) is not None:
            break
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "tpi_session_busy"
    assert issue.translation_placeholders["host"] == "127.0.0.1"
    assert issue.severity is ir.IssueSeverity.WARNING
    assert not issue.is_fixable

    replacement = FakeEnvisalinkServer(password="user")
    await replacement.start(port)
    refuse["session"] = False
    try:
        for _ in range(60):
            await asyncio.sleep(0.05)
            await hass.async_block_till_done()
            if registry.async_get_issue(DOMAIN, issue_id) is None:
                break
        assert registry.async_get_issue(DOMAIN, issue_id) is None
        await unload_entry(hass, entry)
    finally:
        await replacement.stop()


async def test_removing_the_entry_takes_its_repair_issue_with_it(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4)
    issue_id = f"tpi_session_busy_{entry.entry_id}"
    entry.runtime_data._async_raise_connection_issue()
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_refused_first_command_is_retried_and_the_socket_released(
    hass, fake_server, monkeypatch
):
    # The login works but the zone timer dump is refused: a retry, not a
    # crash, and the single TPI slot is given back so the retry can log in.
    disconnects: list[bool] = []
    real_disconnect = EnvisalinkClient.disconnect

    async def _dump(self):
        raise TPICommandError("Unknown Command")

    async def _disconnect(self):
        disconnects.append(True)
        await real_disconnect(self)

    monkeypatch.setattr(EnvisalinkClient, "dump_zone_timers", _dump)
    monkeypatch.setattr(EnvisalinkClient, "disconnect", _disconnect)
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(fake_server, num_zones=4))
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    # Closed by the coordinator (and again by core's on-unload cleanup, which
    # is idempotent), and no reconnect loop was left running for the retry to
    # trip over.
    assert disconnects
    assert not entry._background_tasks


async def test_actions_exist_before_any_entry_and_refuse_an_unknown_one(hass):
    assert await async_setup_component(hass, DOMAIN, {})
    for action in ACTIONS:
        assert hass.services.has_service(DOMAIN, action)
    with pytest.raises(ServiceValidationError) as raised:
        await hass.services.async_call(
            DOMAIN,
            "send_keystrokes",
            {"entry_id": "nope", "partition": 1, "keys": "*101#"},
            blocking=True,
        )
    assert raised.value.translation_key == "entry_not_found"


async def test_actions_refuse_an_unloaded_entry(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4)
    await unload_entry(hass, entry)
    with pytest.raises(ServiceValidationError) as raised:
        await hass.services.async_call(
            DOMAIN,
            "toggle_zone_bypass",
            {"entry_id": entry.entry_id, "zone": 1},
            blocking=True,
        )
    assert raised.value.translation_key == "not_loaded"


async def test_arming_without_any_code_is_a_validation_error(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4, user_code="")
    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    with pytest.raises(ServiceValidationError) as raised:
        await hass.services.async_call(
            "alarm_control_panel",
            "alarm_disarm",
            {"entity_id": alarm_entity_id},
            blocking=True,
        )
    assert raised.value.translation_key == "no_code"
    assert not [d for c, d in fake_server.received if c == "03"]
    await unload_entry(hass, entry)


async def test_disarm_types_the_default_code(hass, fake_server):
    entry = await setup_entry(hass, fake_server, num_zones=4, user_code="1234")
    alarm_entity_id = _entity_id(hass, entry, "alarm_control_panel", "partition_1")
    await hass.services.async_call(
        "alarm_control_panel",
        "alarm_disarm",
        {"entity_id": alarm_entity_id},
        blocking=True,
    )
    await asyncio.sleep(0.05)
    keys = "".join(d.split(",", 1)[1] for c, d in fake_server.received if c == "03")
    assert keys == "12341"
    await unload_entry(hass, entry)


async def test_setup_leaves_registry_entries_it_does_not_own(hass, fake_server):
    # The orphan sweep only touches unique ids this entry built, so an entry
    # registered under the same config entry by anything else survives it.
    entry = await setup_entry(hass, fake_server, num_zones=4)
    registry = er.async_get(hass)
    foreign = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "somewhere_else_zone_99",
        config_entry=entry,
        suggested_object_id="foreign_zone_99",
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(foreign.entity_id) is not None
    await unload_entry(hass, entry)


async def test_diagnostics_redact_every_code(hass, fake_server):
    entry = await setup_entry(
        hass,
        fake_server,
        num_zones=4,
        options={"installer_code": "4112", "user_code": "1234"},
    )
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["config_entry"]["data"]["password"] == "**REDACTED**"
    assert diagnostics["config_entry"]["data"]["user_code"] == "**REDACTED**"
    assert diagnostics["config_entry"]["options"]["installer_code"] == "**REDACTED**"
    assert diagnostics["config_entry"]["options"]["user_code"] == "**REDACTED**"
    assert set(diagnostics["zones"]) == {"1", "2", "3", "4"}
    assert diagnostics["last_event"]["name"] == "keypad_update"
    text = str(diagnostics)
    assert "4112" not in text
    assert "1234" not in text
    await unload_entry(hass, entry)


async def test_diagnostics_redact_the_panel_address_and_zone_names(hass, fake_server):
    """The file is downloaded to be pasted into a public issue."""
    entry = await setup_entry(
        hass,
        fake_server,
        num_zones=2,
        mac="00:1c:2a:aa:bb:cc",
        options={"zone_names": {"1": "Jane Doe's bedroom window"}},
    )
    # The keypad's alpha display repeats the installer's zone descriptors, so
    # last_event carries the same room-and-people text as the zone names.
    await fake_server.push("00", "1,8,0,00,FAULT 01 JANE DOE BEDROOM")
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["config_entry"]["data"]["host"] == "**REDACTED**"
    assert diagnostics["config_entry"]["data"]["mac"] == "**REDACTED**"
    assert diagnostics["config_entry"]["options"]["zone_names"] == "**REDACTED**"
    assert diagnostics["last_event"]["name"] == "keypad_update"
    assert diagnostics["last_event"]["fields"]["alpha"] == "**REDACTED**"
    assert diagnostics["last_event"]["fields"]["partition"] == "01"
    text = str(diagnostics)
    assert "127.0.0.1" not in text
    assert "00:1c:2a:aa:bb:cc" not in text
    assert "Jane Doe" not in text
    assert "BEDROOM" not in text

    # Every code that is not %00, not %03 and not a ^xx ack has its whole
    # payload copied to last_event.fields["raw"] by client.py. %20 is the
    # module's own debug frame and carries free text.
    await fake_server.push("20", "Zzsecretzone01")
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["last_event"]["code"] == "%20"
    assert diagnostics["last_event"]["fields"]["raw"] == "**REDACTED**"
    assert "Zzsecretzone01" not in str(diagnostics)
    await unload_entry(hass, entry)
