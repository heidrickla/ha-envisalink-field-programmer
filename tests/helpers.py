"""Shared test helpers: a minimal fake Envisalink TPI server.

Implements the protocol the hardware speaks (see client.py's module
docstring): a plain-text ``Login:``/``OK``/``FAILED`` handshake,
then ``%CODE,DATA$`` (server -> client) / ``^CODE,DATA$`` (client -> server)
framing with no checksum.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

# Frames captured from a VISTA-21iP behind an EVL-4 on 2026-12-13.
PROGRAM_MODE_ENTRY_FRAME = "%00,01,0040,20,00,Installer Code                20$"
DISARMED_READY_FRAME = "%00,01,1C08,08,00,****DISARMED****  Ready to Arm  $"
# The same display from a second partition, which says nothing about Program
# Mode opened on partition 1.
PARTITION_2_DISARMED_READY_FRAME = DISARMED_READY_FRAME.replace("%00,01,", "%00,02,", 1)


def keypad_frame(
    field_: str, alpha: str, icons: str = "0040", partition: int = 1, beep: str = "00"
) -> str:
    """A ``%00`` keypad display frame as the EVL-4 sends it: 32 characters of text."""
    assert len(alpha) <= 32, alpha
    return f"%00,{partition:02d},{icons},{field_},{beep},{alpha:<32}$"


@dataclass
class FakeZone:
    """One zone's *56 settings as the fake panel holds them."""

    zone_type: int = 1
    partition: int = 1
    report: str = "01"  # the report code's first digit, as the prompt shows it
    hardwire: str = "0"
    response: str = "1"
    input_type: str = "2"


_ZONE_TYPE_NAMES = {0: "Not Used", 1: "Entry/Exit 1", 3: "Perimeter", 9: "Fire"}
_SUMMARY_WIRING = {"0": "EL", "1": "NC", "2": "NO", "3": "ZD", "4": "DB"}
_HARDWIRE_NAMES = {"0": "EOL", "1": "NC", "2": "NO", "3": "Zone Doubled", "4": "DB"}
_TIMING_LABELS = {
    "34": "Exit Delay 1 2",
    "35": "Entry 1 Dly 1 2",
    "36": "Entry 2 Dly 1 2",
}
_AUTO_STAY_LABEL = "Auto Stay Opt"
_CROSS_ZONE_LABEL = "Cross Zn Timer"
# The value prompts of a zone and how many digits each takes.
_WIDTH = {
    "zone_type": 2,
    "partition": 1,
    "report": 2,
    "hardwire": 1,
    "response": 1,
    "input_type": 1,
}


@dataclass
class FakeVistaMenu:
    """The VISTA-21iP's *56 and *34-*36 keypad prompts, scripted from captures.

    Built from tests/fixtures/vista21ip-capture-walk-20261217.log (Lewis at the
    keypad) and vista21ip-driven-20261217.log (each key typed over the TPI):
    each key is answered with the display that followed it on the panel.
    "0" alone moves SET TO CONFIRM and PROGRAM ALPHA on, a zone number needs
    "*", the summary shows again after a zone's last prompt, "00" quits the
    zone menu at once, a value prompt waits for "*", and each digit of a delay
    field shows as a two-digit field. Auto-stay arm (*84) is scripted from
    vista21ip-driven-84-20261217.log: its one digit shows, then the panel moves
    on to *85 (Cross Zn Timer) by itself, where "*" returns to Field?. The *56
    prompt list per zone follows the settings below; the defaults are the
    21iP's with zone doubling off.
    """

    partition_prompt: bool = True
    board_zones: range = range(1, 9)
    hardwire_zones: range = range(2, 9)
    doubled_zones: range = range(0)
    # Value prompts that move on once their digits are in, which no captured
    # VISTA-21iP prompt did.
    auto_advance: set[str] = field(default_factory=set)
    # Answer no key after this many: a panel that went quiet.
    silent_after: int | None = None
    # Show the next summary for this zone instead: a zone number not taken.
    summary_zone: int | None = None
    zones: dict[int, FakeZone] = field(default_factory=dict)
    # Each delay field's four digits: partition 1's entry, then partition 2's.
    timing: dict[str, list[str]] = field(
        default_factory=lambda: {
            "34": list("6000"),
            "35": list("3000"),
            "36": list("3000"),
        }
    )
    # *84's value, 0-3, and *85's, which only a digit typed there changes.
    auto_stay: str = "0"
    cross_zone: str = "00"
    state: str = "idle"
    keys: int = 0
    zone: int = 0
    next_zone: int = 1
    shown: str = ""
    typed: str = ""
    prompts: list[str] = field(default_factory=list)
    at: int = 0
    second_summary: bool = False
    timing_field: str = ""
    timing_typed: int = 0

    def enter(self) -> None:
        """Program Mode opened: the entry prompt shows."""
        self.state = "installer_code"
        self.next_zone = 1

    def leave(self) -> None:
        self.state = "idle"

    def zone_values(self, zone: int) -> FakeZone:
        return self.zones.setdefault(zone, FakeZone())

    def press(self, key: str) -> list[str]:
        """The displays the panel shows after ``key``."""
        if self.state == "idle":
            return []
        self.keys += 1
        if self.silent_after is not None and self.keys > self.silent_after:
            return []
        frames: list[str] = getattr(self, f"_on_{self.state}")(key)
        return frames

    # --- Field? ---------------------------------------------------------------

    def _field(self) -> list[str]:
        self.state = "field"
        self.typed = ""
        return [keypad_frame("FF", "Field?", "0C40")]

    def _on_installer_code(self, key: str) -> list[str]:
        return self._field() if key == "*" else []

    def _on_field(self, key: str) -> list[str]:
        if key == "*":
            return self._field()
        if not key.isdigit():
            return []
        self.typed += key
        if len(self.typed) == 1:
            return [keypad_frame(f"F{key}", f"{'Field?':<31}{key}", "0840")]
        number, self.typed = self.typed, ""
        if number == "56":
            self.state = "set_to_confirm"
            return [keypad_frame("F5", "Set to Confirm? 0=No,1=Yes     0", "0C40")]
        if number in _TIMING_LABELS:
            return self._timing_open(number)
        if number == "84":
            return self._auto_stay_open()
        # *99 leaves (the server reports it); anything else is not scripted.
        self.state = "idle" if number == "99" else "other"
        return []

    def _on_other(self, key: str) -> list[str]:
        return []

    # --- *56 ------------------------------------------------------------------

    def _on_set_to_confirm(self, key: str) -> list[str]:
        if key in "0*":
            return self._enter_zone()
        self.state = "other"
        return []

    def _enter_zone(self) -> list[str]:
        self.state = "enter_zone"
        self.typed = ""
        self.shown = f"{self.next_zone:02d}"
        return [self._enter_zone_frame()]

    def _enter_zone_frame(self) -> str:
        return keypad_frame(self.shown, f"Enter Zn Num.   (00=Quit)     {self.shown}")

    def _on_enter_zone(self, key: str) -> list[str]:
        if key.isdigit():
            self.typed = (self.typed + key) if len(self.typed) < 2 else key
            if self.typed == "00":
                self.state = "enter_star_or_hash"
                return [keypad_frame("FF", "Enter * or #", "0C40")]
            # Each digit overwrites the next place of the number shown.
            self.shown = (self.typed + self.shown[len(self.typed) :])[:2]
            return [self._enter_zone_frame()]
        if key == "*":
            # Whatever number shows is taken, the filled-in one included.
            self.zone = int(self.shown)
            self.state = "summary"
            self.second_summary = False
            return [self._summary()]
        return []

    def _kind(self, zone: int) -> str:
        if zone in self.doubled_zones:
            return "doubled"
        return "board" if zone in self.board_zones else "aux"

    def _summary(self) -> str:
        shown_zone = self.zone if self.summary_zone is None else self.summary_zone
        self.summary_zone = None
        values = self.zone_values(self.zone)
        report = f"{int(values.report):X}0"
        kind = self._kind(self.zone)
        if kind == "aux":
            head, tail = "Zn ZT P RC IN:AD", "AW:08"
        else:
            head = "Zn ZT P RC HW:RT"
            wiring = _SUMMARY_WIRING[values.hardwire]
            tail = "ZD:-" if kind == "doubled" else f"{wiring}:{values.response}"
        line = f"{shown_zone:02d} {values.zone_type:02d} {values.partition} {report} {tail}"
        return keypad_frame(f"{shown_zone:02d}", f"{head}{line}")

    def _on_summary(self, key: str) -> list[str]:
        if key != "*":
            return [self._summary()]
        if self.second_summary:
            self.state = "program_alpha"
            return [self._program_alpha_frame()]
        self.prompts = ["zone_type"]
        if self.partition_prompt:
            self.prompts.append("partition")
        self.prompts.append("report")
        kind = self._kind(self.zone)
        if kind == "board":
            if self.zone in self.hardwire_zones:
                self.prompts.append("hardwire")
            self.prompts.append("response")
        elif kind == "aux":
            self.prompts.append("input_type")
        self.at = 0
        return self._show_prompt()

    def _value(self, name: str) -> str:
        value = getattr(self.zone_values(self.zone), name)
        if name in ("zone_type", "partition"):
            return f"{value:0{_WIDTH[name]}d}"
        return str(value)

    def _show_prompt(self) -> list[str]:
        self.state = "zone_prompt"
        self.typed = ""
        self.shown = self._value(self.prompts[self.at])
        return [self._prompt_frame()]

    def _prompt_frame(self) -> str:
        n = f"{self.zone:02d}"
        name = self.prompts[self.at]
        value = self.shown
        if name == "zone_type":
            label = _ZONE_TYPE_NAMES.get(int(value), "Zone Type")
            return keypad_frame(value, f"{n} Zone Type    {label:<14}{value}")
        if name == "partition":
            return keypad_frame("01", f"{n + ' Partition':<16}{value:>16}", "0C40")
        if name == "report":
            return keypad_frame("10", f"{n} Report Code  1st {value} 2nd 00 10")
        if name == "hardwire":
            label = _HARDWIRE_NAMES[value]
            return keypad_frame("10", f"{n} Hardwire Type{label:<15}{value}", "0C40")
        label = "Resp Time" if name == "response" else "Input Type"
        return keypad_frame("10", f"{n + ' ' + label:<16}{value:>16}", "0C40")

    def _on_zone_prompt(self, key: str) -> list[str]:
        name = self.prompts[self.at]
        width = _WIDTH[name]
        if key.isdigit():
            self.typed = (self.typed + key) if len(self.typed) < width else key
            self.shown = (self.typed + self.shown[len(self.typed) :])[:width]
            if name in self.auto_advance and len(self.typed) == width:
                return self._accept()
            return [self._prompt_frame()]
        if key == "*":
            return self._accept()
        return [self._prompt_frame()]

    def _accept(self) -> list[str]:
        name = self.prompts[self.at]
        values = self.zone_values(self.zone)
        current = getattr(values, name)
        setattr(
            values, name, int(self.shown) if isinstance(current, int) else self.shown
        )
        self.at += 1
        if self.at < len(self.prompts):
            return self._show_prompt()
        self.state = "summary"
        self.second_summary = True
        return [self._summary()]

    def _program_alpha_frame(self) -> str:
        return keypad_frame(
            f"{self.zone:02d}", "Program Alpha?  0=No,1=Yes     0", "0C40"
        )

    def _on_program_alpha(self, key: str) -> list[str]:
        if key in "0*":
            self.next_zone = self.zone + 1
            return self._enter_zone()
        if key == "1":
            # Alpha descriptor editing, where the failed write of 2026-12-17 went.
            self.state = "other"
            return [keypad_frame("00", "CUSTOM? 00")]
        return [self._program_alpha_frame()]

    def _on_enter_star_or_hash(self, key: str) -> list[str]:
        return self._field() if key == "*" else []

    # --- *34, *35, *36 ----------------------------------------------------------

    def _timing_alpha(self, value: str) -> str:
        return f"{_TIMING_LABELS[self.timing_field]:<30}{value:>2}"

    def _timing_open(self, number: str) -> list[str]:
        self.state = "timing"
        self.timing_field = number
        self.timing_typed = 0
        return [
            keypad_frame(f"F{number[0]}", self._timing_alpha(number[0]), "0840"),
            keypad_frame(number, self._timing_alpha(number)),
            # The cursor blinks: the same prompt with its field blank.
            keypad_frame("FF", self._timing_alpha(""), "0C40"),
        ]

    def _on_timing(self, key: str) -> list[str]:
        if key == "*":
            blank = keypad_frame("FF", self._timing_alpha(""), "0C40")
            return [blank, *self._field()]
        if not key.isdigit():
            return []
        self.timing[self.timing_field][self.timing_typed] = key
        self.timing_typed += 1
        if self.timing_typed == 4:
            following = str(int(self.timing_field) + 1)
            if following in _TIMING_LABELS:
                return self._timing_open(following)
            self.state = "other"
            return []
        return [keypad_frame(f"0{key}", self._timing_alpha(f"0{key}"))]

    # --- *84, *85 -----------------------------------------------------------------

    def _auto_stay_open(self) -> list[str]:
        self.state = "auto_stay"
        return [
            keypad_frame("F8", f"{_AUTO_STAY_LABEL:<31}8", "0840"),
            keypad_frame("84", f"{_AUTO_STAY_LABEL:<30}84"),
            keypad_frame("FF", _AUTO_STAY_LABEL, "0C40"),
        ]

    def _on_auto_stay(self, key: str) -> list[str]:
        if key == "*":
            return [keypad_frame("FF", _AUTO_STAY_LABEL, "0C40"), *self._field()]
        if key not in "0123":
            return []
        self.auto_stay = key
        self.state = "cross_zone"
        return [
            keypad_frame("0" + key, f"{_AUTO_STAY_LABEL:<30}0{key}", beep="03"),
            # About a second later the panel moves on to *85 by itself.
            keypad_frame(self.cross_zone, f"{_CROSS_ZONE_LABEL:<30}{self.cross_zone}"),
            keypad_frame("85", f"{_CROSS_ZONE_LABEL:<30}85"),
            keypad_frame("FF", _CROSS_ZONE_LABEL, "0C40"),
        ]

    def _on_cross_zone(self, key: str) -> list[str]:
        if key == "*":
            return [keypad_frame("FF", _CROSS_ZONE_LABEL, "0C40"), *self._field()]
        # A digit here would change *85: never scripted.
        self.state = "other"
        return []


class FakeEnvisalinkServer:
    """A minimal fake EVL TPI server for one connection at a time."""

    def __init__(self, password: str = "user") -> None:
        self.password = password
        self.login_eol = b"\r\n"
        # (code, data) pairs received from the client, code without its "^"
        # sentinel, e.g. ("03", "1,4") for a keypress of "4" to partition 1.
        self.received: list[tuple[str, str]] = []
        # Like the real EVL, acknowledge every command with "^<code>,00$".
        # Tests can disable this to simulate an unresponsive EVL, or script
        # specific responses per command code (each entry consumed once,
        # then back to "00") to simulate buffer overruns / rejections. A None
        # entry holds that acknowledgement back until release_held_acks().
        self.ack_commands = True
        self.scripted_responses: dict[str, list[str | None]] = {}
        self._held_acks: list[str] = []
        # Close the connection, unanswered, once the typed keys end with this:
        # the module dropping the session part-way through a sequence.
        self.drop_on: str | None = None
        # Stands in for the real module's single TPI session: while this is
        # above zero the server sends the login prompt, reads the password and
        # then closes without answering, which is exactly what the hardware
        # did on 2026-09-05 when a client connected 4 ms after another let go.
        self.drop_logins = 0
        # With this set the server behaves like the real module, which admits
        # one TPI client at a time: a connection arriving while another is
        # still open is dropped during login exactly as above.
        self.single_session = False
        # Stands in for the panel's Program Mode reports: once the typed keys
        # end with this entry it sends CID 627 (Program Mode Entry), and *99
        # typed while open sends 628. None keeps the panel silent, as one with
        # a wrong installer code, armed, or locked out with *98 would be.
        self.program_mode_entry: str | None = "4112800"
        self.report_exit = True
        # "keypad" reports Program Mode the way the VISTA-21iP behind an EVL-4
        # did on 2026-12-13: no CID events, only the keypad display, with the
        # entry prompt on opening and the disarmed display after *99.
        self.program_mode_style = "cid"
        # More reports, keyed by what the typed keys end with, sent in the
        # same write as the keypress's acknowledgement.
        self.extra_reports: dict[str, str] = {}
        # The keypad's Program Mode prompts, answering each key typed while
        # Program Mode is open.
        self.menu = FakeVistaMenu()
        self.in_program_mode = False
        self._typed = ""
        # How the panel answers ^01,<n> (change default partition): with a
        # keypad update for partition n if the panel has it. Whether a real
        # EnvisaLink does this is unverified; a test of a quiet module or a
        # panel with fewer partitions than the entry counts turns it off or
        # lowers panel_partitions.
        self.answer_partition_requests = True
        self.panel_partitions = 8
        self.partition_report = "1008,0,00,READY"
        self.partition_requests: list[int] = []
        self.default_partition = 1
        # Connections accepted, connections still open, and connections whose
        # handler has finished, so a test can assert a disconnect landed.
        self.connections = 0
        self.open_connections = 0
        self.closed_connections = 0
        self._server: asyncio.AbstractServer | None = None
        self._writer: asyncio.StreamWriter | None = None
        self.port: int = 0

    async def start(self, port: int = 0) -> None:
        """Listen on a free loopback port, or on ``port`` to stand in for a restarted EVL."""
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._writer is not None:
            self._writer.close()
        if self._server is not None:
            self._server.close()
            # Deliberately not awaiting wait_closed(): on Python 3.12+,
            # Server.wait_closed() blocks until every accepted connection's
            # transport has fully detached, not just the listening socket,
            # so a test that stops the server on a still-connected client --
            # which is how the reconnect tests simulate the module going
            # away -- would hang here. We only need the listening port freed
            # for the next test, which close() alone guarantees.

    async def enter_program_mode(self) -> None:
        """Open Program Mode as someone at the keypad would, and report it."""
        self.in_program_mode = True
        self._typed = ""
        self.menu.enter()
        await self.push("03", "1627" + "01" + "000")

    async def release_held_acks(self) -> None:
        """Send the acknowledgements held back by None responses, late."""
        assert self._writer is not None
        held, self._held_acks = self._held_acks, []
        self._writer.write("".join(held).encode("ascii"))
        await self._writer.drain()

    async def push(self, code: str, data: str = "") -> None:
        """Send a "%CODE,DATA$" frame to the connected client."""
        assert self._writer is not None
        self._writer.write(f"%{code},{data}$".encode("ascii"))
        await self._writer.drain()

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.connections += 1
        # Counted before the handshake: the module's slot is taken by the
        # connection, not by the login that follows it.
        busy = self.single_session and self.open_connections > 0
        self.open_connections += 1
        try:
            await self._serve(reader, writer, busy=busy)
        finally:
            self.open_connections -= 1
            self.closed_connections += 1

    async def _serve(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        busy: bool = False,
    ) -> None:
        writer.write(b"Login:" + self.login_eol)
        await writer.drain()
        try:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=5)
        except TimeoutError, asyncio.IncompleteReadError:
            return
        password = raw.decode("ascii", errors="ignore").strip("\r\n")

        if busy or self.drop_logins > 0:
            # Either another client holds the single session, or the module
            # has not noticed the last one went: it answers nothing at all
            # and drops the connection.
            if not busy:
                self.drop_logins -= 1
            writer.close()
            return

        # Only a connection that gets this far owns the writer push() uses.
        self._writer = writer
        if password == self.password:
            writer.write(b"OK" + self.login_eol)
        else:
            writer.write(b"FAILED" + self.login_eol)
        await writer.drain()
        if password != self.password:
            writer.close()
            return

        buffer = ""
        try:
            while True:
                chunk = await reader.read(512)
                if not chunk:
                    break
                buffer += chunk.decode("ascii", errors="ignore")
                frames = buffer.split("$")
                buffer = frames.pop()
                for raw_frame in frames:
                    parsed = self._record_frame(raw_frame)
                    if parsed is None:
                        continue
                    if self.drop_on is not None and parsed[0] == "03":
                        typed = self._typed + parsed[1].split(",", 1)[-1]
                        if typed.endswith(self.drop_on):
                            self._typed = typed
                            writer.close()
                            return
                    # One write, so the client reads the acknowledgement and the
                    # panel's reports together, as one TCP segment can carry them.
                    out = ""
                    response: str | None = "00"
                    if self.ack_commands:
                        code, _ = parsed
                        response = self._next_response(code)
                        if response is None:
                            # Held back, but the panel still got the key.
                            self._held_acks.append(f"^{code},00$")
                            response = "00"
                        else:
                            out += f"^{code},{response}$"
                    # A refused command never reaches the panel.
                    if response == "00":
                        out += "".join(
                            r if r.startswith("%") else f"%03,{r}$"
                            for r in self._panel_reports(*parsed)
                        )
                        out += self._partition_answer(*parsed)
                    if out:
                        writer.write(out.encode("ascii"))
                        await writer.drain()
        except asyncio.IncompleteReadError, ConnectionResetError:
            pass

    def _panel_reports(self, code: str, data: str) -> list[str]:
        """The CID events the panel reports after this keypress."""
        if code != "03" or "," not in data:
            return []
        keys = data.split(",", 1)[1]
        menu_frames = [
            frame
            for key in keys
            if self.in_program_mode
            for frame in self.menu.press(key)
        ]
        self._typed += keys
        reports = [
            r for end, r in self.extra_reports.items() if self._typed.endswith(end)
        ]
        # qualifier, CID event, partition 01, zone or user 000
        keypad = self.program_mode_style == "keypad"
        if not self.in_program_mode and self.program_mode_entry is not None:
            if self._typed.endswith(self.program_mode_entry):
                self.in_program_mode = True
                self.menu.enter()
                reports.insert(
                    0, PROGRAM_MODE_ENTRY_FRAME if keypad else "1627" + "01" + "000"
                )
        elif self.in_program_mode and self._typed.endswith("*99"):
            self.in_program_mode = False
            self.menu.leave()
            if self.report_exit:
                reports.append(
                    DISARMED_READY_FRAME if keypad else "1628" + "01" + "000"
                )
        return menu_frames + reports

    def _partition_answer(self, code: str, data: str) -> str:
        """The keypad update the panel sends when the default partition changes."""
        if code != "01" or not data.isdigit():
            return ""
        partition = int(data)
        self.partition_requests.append(partition)
        self.default_partition = partition
        if not self.answer_partition_requests or partition > self.panel_partitions:
            return ""
        return f"%00,{partition:02d},{self.partition_report}$"

    def _next_response(self, code: str) -> str | None:
        queue = self.scripted_responses.get(code)
        if queue:
            return queue.pop(0)
        return "00"

    def _record_frame(self, raw_frame: str) -> tuple[str, str] | None:
        frame = raw_frame
        for idx, char in enumerate(raw_frame):
            if char in "%^":
                frame = raw_frame[idx:]
                break
        if len(frame) >= 4 and frame[3] == ",":
            parsed = (frame[1:3], frame[4:])
            self.received.append(parsed)
            return parsed
        return None
