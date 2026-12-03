"""Integration-style tests for EnvisalinkClient against a fake TPI TCP server.

Runs a real asyncio TCP server on localhost so the client exercises actual
socket I/O (framing, buffering, disconnects) rather than hand-mocked streams.
"""

from __future__ import annotations

import asyncio

import pytest

from tests import pure
from tests.helpers import FakeEnvisalinkServer

client = pure.load("client")
EnvisalinkClient = client.EnvisalinkClient
TPIAuthError = client.TPIAuthError
TPICommandError = client.TPICommandError
TPIConnectionError = client.TPIConnectionError


@pytest.fixture
async def fake_server():
    server = FakeEnvisalinkServer()
    await server.start()
    yield server
    await server.stop()


async def test_successful_login_and_keepalive(fake_server):
    events = []
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=events.append
    )
    await client.connect()
    try:
        assert client.connected
        await client.keep_alive()
        await asyncio.sleep(0.05)
        assert ("00", "") in fake_server.received
    finally:
        await client.disconnect()


async def test_wrong_password_raises_auth_error(fake_server):
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "wrong", event_callback=lambda e: None
    )
    with pytest.raises(TPIAuthError):
        await client.connect()


async def test_connection_refused_raises_connection_error():
    client = EnvisalinkClient("127.0.0.1", 1, "user", event_callback=lambda e: None)
    with pytest.raises((TPIConnectionError, OSError)):
        await client.connect()


async def test_events_are_delivered_to_callback(fake_server):
    events = []
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=events.append
    )
    await client.connect()
    try:
        await fake_server.push("00", "1,1020,0,08,ready")
        await asyncio.sleep(0.05)
        assert any(e.code == "%00" and e.fields.get("partition") == "1" for e in events)
    finally:
        await client.disconnect()


async def test_disconnect_callback_invoked_on_server_close(fake_server):
    disconnects = []
    disconnected = asyncio.Event()

    def on_disconnect(arg):
        disconnects.append(arg)
        disconnected.set()

    client = EnvisalinkClient(
        "127.0.0.1",
        fake_server.port,
        "user",
        event_callback=lambda e: None,
        disconnect_callback=on_disconnect,
    )
    await client.connect()
    await fake_server.stop()
    # Waits for the callback rather than a fixed 0.1 s, which a loaded host overran.
    await asyncio.wait_for(disconnected.wait(), timeout=5)
    await asyncio.sleep(0.1)
    assert len(disconnects) == 1


async def test_send_keystrokes_sends_one_character_per_frame(fake_server):
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=lambda e: None
    )
    await client.connect()
    try:
        async with client.keypad() as type_keys:
            await type_keys(1, "1234", lambda: None, lambda: None, lambda: None)
        await asyncio.sleep(0.05)
        keypress_frames = [d for c, d in fake_server.received if c == "03"]
        assert keypress_frames == ["1,1", "1,2", "1,3", "1,4"]
    finally:
        await client.disconnect()


async def test_send_retries_keypress_after_buffer_overrun(fake_server):
    # The EVL answers 01 ("Receive Buffer Overrun") when a command arrives
    # while the previous one is still being processed; the client must
    # re-send rather than silently dropping the keystroke.
    fake_server.scripted_responses["03"] = ["01"]
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=lambda e: None
    )
    await client.connect()
    try:
        await client.send_keypress(1, "4", lambda: None)
        keypress_frames = [d for c, d in fake_server.received if c == "03"]
        assert keypress_frames == ["1,4", "1,4"]
    finally:
        await client.disconnect()


async def test_send_raises_on_rejected_command(fake_server):
    fake_server.scripted_responses["03"] = ["02"]  # Unknown Command
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=lambda e: None
    )
    await client.connect()
    try:
        with pytest.raises(TPICommandError, match="Unknown Command"):
            await client.send_keypress(1, "4", lambda: None)
    finally:
        await client.disconnect()


async def test_send_raises_when_ack_never_arrives(fake_server):
    fake_server.ack_commands = False
    client = EnvisalinkClient(
        "127.0.0.1",
        fake_server.port,
        "user",
        event_callback=lambda e: None,
        ack_timeout=0.2,
    )
    await client.connect()
    try:
        with pytest.raises(TPICommandError, match="no acknowledgement"):
            await client.keep_alive()
    finally:
        await client.disconnect()


async def test_keystrokes_wait_for_each_ack_before_next_send(fake_server):
    # Regression test for the arm/disarm bug: every keypress command must
    # wait for its ack before the next is written, so the wire order is
    # strictly command, ack, command, ack... rather than a burst of
    # commands the EVL would reject with buffer overruns.
    acks_seen: list[str] = []
    client = EnvisalinkClient(
        "127.0.0.1",
        fake_server.port,
        "user",
        event_callback=lambda e: acks_seen.append(e.code) if e.code == "^03" else None,
    )
    await client.connect()
    try:
        async with client.keypad() as type_keys:
            await type_keys(1, "1234", lambda: None, lambda: None, lambda: None)
        # All four keypresses were delivered (none dropped)...
        keypress_frames = [d for c, d in fake_server.received if c == "03"]
        assert keypress_frames == ["1,1", "1,2", "1,3", "1,4"]
        # ...and each one's ack came back before send_keystrokes returned,
        # which can only happen if sends were serialized on the acks.
        assert acks_seen == ["^03"] * 4
    finally:
        await client.disconnect()


async def test_dump_zone_timers_sends_expected_command(fake_server):
    client = EnvisalinkClient(
        "127.0.0.1", fake_server.port, "user", event_callback=lambda e: None
    )
    await client.connect()
    try:
        await client.dump_zone_timers()
        await asyncio.sleep(0.05)
        assert ("02", "") in fake_server.received
    finally:
        await client.disconnect()
