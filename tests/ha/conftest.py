"""Fixtures for the Home Assistant layer tests.

These need pytest-homeassistant-custom-component and skip as a whole when it
is absent, so the pure protocol tests one level up still run on a bare
checkout. This conftest lives in its own directory on purpose: a conftest
applies to everything at or below it, and the harness's machinery would
otherwise attach to the pure tests too.

Two things here are unusual and both are deliberate:

1. The integration is mirrored into the harness's own
   ``testing_config/custom_components`` directory before the session starts,
   which is where ``enable_custom_integrations`` looks for custom
   integrations (see ``get_test_config_dir``), not this repo's tree.

2. ``pytest_socket.disable_socket`` is neutered at import time. The harness
   calls it before every test, and the tests here open real loopback TCP
   connections against an in-process fake Envisalink server. Module import is
   the earliest deterministic point before the harness's own
   pytest_runtest_setup runs. The Windows event loop's own socket needs are
   separate and are handled by ``tests/winposix.py``.
"""

from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from tests.winposix import install_ha_layer_shims  # noqa: E402

install_ha_layer_shims()

import pytest_socket  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
)

from custom_components.envisalink_field_programmer.const import DOMAIN  # noqa: E402
from tests.helpers import FakeEnvisalinkServer  # noqa: E402

REPO_ROOT = Path(__file__).parent.parent.parent
SOURCE = REPO_ROOT / "custom_components" / "envisalink_field_programmer"
SOURCE_MODULE = "custom_components.envisalink_field_programmer"

PASSWORD = "user"


def _mirror_into_test_config_dir() -> None:
    import pytest_homeassistant_custom_component.common as ha_test_common

    dest_root = Path(ha_test_common.get_test_config_dir("custom_components"))
    dest = dest_root / "envisalink_field_programmer"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        SOURCE,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "www"),
    )


# pytest-xdist's workers start with the environment of the process that started them, so what
# that process has mirrored they leave alone: one deleting it while another reads it is a race.
if "EFP_TESTS_MIRRORED" not in os.environ:
    _mirror_into_test_config_dir()
    os.environ["EFP_TESTS_MIRRORED"] = "1"

pytest_socket.disable_socket = lambda *args, **kwargs: None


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
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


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
