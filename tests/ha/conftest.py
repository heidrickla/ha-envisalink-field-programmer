"""HA tests use the integration on the project path and a loopback panel."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.envisalink_field_programmer.const import DOMAIN
from tests.helpers import FakeEnvisalinkServer

SOURCE_MODULE = "custom_components.envisalink_field_programmer"
PASSWORD = "user"


@pytest.fixture(autouse=True)
async def enable_event_loop_debug() -> None:
    """The plugin's loop checks without the call stack every future would record.

    set_debug switches on the checks for callbacks on the wrong thread. get_debug is
    what each new future and task asks before it walks the stack, a third of a run.
    """
    loop = asyncio.get_running_loop()
    loop.set_debug(True)
    loop.get_debug = lambda: False  # type: ignore[method-assign]


@pytest.fixture(autouse=True)
def no_probe_settle():
    """The probe's settle is the real module's reaction time; the fake server
    frees its slot at once. test_the_probe_settles_after_its_close checks the
    settle is still asked for. patch, not monkeypatch: tests call undo()."""
    with patch(f"{SOURCE_MODULE}.config_flow.PROBE_SETTLE_DELAY", 0):
        yield


@pytest.fixture(autouse=True)
def short_prompt_timeout():
    """The fake panel shows each prompt at once; a test that stops a walk on
    silence should not wait the real 10 seconds for it."""
    with patch(f"{SOURCE_MODULE}.field_programming_services.GUIDED_PROMPT_TIMEOUT", 1):
        yield


@pytest.fixture
async def fake_server():
    """A fake Envisalink speaking the real TPI protocol on a loopback port."""
    server = FakeEnvisalinkServer(password=PASSWORD)
    await server.start()
    yield server
    await server.stop()


def entry_data(fake_server: FakeEnvisalinkServer, **overrides) -> dict:
    """Config entry data pointing at the fake server."""
    data = {
        "host": "127.0.0.1",
        "port": fake_server.port,
        "password": PASSWORD,
        "panel_model": "vista_21ip",
        "user_code": "1234",
        "num_partitions": 1,
        "num_zones": 8,
    }
    data.update(overrides)
    return data


async def setup_entry(
    hass,
    fake_server: FakeEnvisalinkServer,
    *,
    options: dict | None = None,
    **overrides,
) -> MockConfigEntry:
    """Add and set up an entry against the fake server; assert it loaded."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=entry_data(fake_server, **overrides),
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Nothing is pushed here: the coordinator asks the panel for each
    # partition's report when the session is established, and the fake panel
    # answers for the partitions it has. A test of a missing report turns the
    # answers off before calling this.
    if fake_server.answer_partition_requests:
        panel_has = {
            n
            for n in range(1, int(entry.data["num_partitions"]) + 1)
            if n <= fake_server.panel_partitions
        }
        for _ in range(100):
            fresh = {
                n
                for n, partition in entry.runtime_data.data.partitions.items()
                if partition.fresh
            }
            if fresh == panel_has:
                break
            await asyncio.sleep(0.001)
        assert fresh == panel_has
    return entry


async def unload_entry(hass, entry: MockConfigEntry) -> None:
    """Unload explicitly so the coordinator's tasks stop before the fake server."""
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
