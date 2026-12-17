"""The keypad prompts a guided operation answers, and the walk that waits for each.

A guided write is a list of stops. Each stop is a keypad prompt the panel must
be showing and the keys typed there. Nothing is typed at a stop until a ``%00``
keypad display from the Program Mode partition shows its prompt, and a display
that is neither the prompt just answered nor the one expected next stops the
walk with nothing more typed. The panel's answer to a key is the only
evidence of where it is, so a walk never recovers by typing more keys.

The prompt texts are the VISTA-21iP's, captured behind an EVL-4 on 2026-12-17
(``tests/fixtures/vista21ip-capture-*-20261217.log``). Each display is
``%00,<partition>,<icons>,<field>,<beep>,<32 characters>``; the two 16
character keypad lines arrive as one string.

Nothing here imports Home Assistant, so the pure test suite loads it by path.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class KeypadDisplay:
    """One keypad display: its field and its 32 characters of text."""

    field: str
    alpha: str

    def text(self) -> str:
        """The display's words with the keypad's padding collapsed, for messages."""
        return " ".join(self.alpha.split())


@dataclass(frozen=True)
class Prompt:
    """A keypad prompt, recognised by its text.

    ``pattern`` must match the whole display text, trailing spaces removed. Its
    ``value`` group, where it has one, is what the prompt shows as the answer.
    """

    label: str
    pattern: str

    def shown(self, display: KeypadDisplay) -> str | None:
        """The value this prompt shows on ``display``, or None if it is another prompt."""
        match = re.fullmatch(self.pattern, display.alpha.rstrip())
        if match is None:
            return None
        return match.groupdict().get("value") or ""


@dataclass(frozen=True)
class Stop:
    """A prompt the panel must show, and the keys typed once it does.

    ``showing`` is the value the prompt must show for the stop to be reached.
    ``accepts`` marks the ``*`` that accepts an answer. Every VISTA-21iP value
    prompt waited for it in the 2026-12-17 driven run, but if a panel moves to
    the next prompt as soon as the digits are in, the walk does not type it.
    """

    prompt: Prompt
    keys: str = ""
    showing: str | None = None
    accepts: bool = False

    def reached_by(self, display: KeypadDisplay) -> bool:
        shown = self.prompt.shown(display)
        return shown is not None and (self.showing is None or shown == self.showing)

    def describe(self) -> str:
        if self.showing is None:
            return self.prompt.label
        return f"{self.prompt.label} {self.showing}"


def answer(prompt: Prompt, digits: str, *, shows: str | None = None) -> list[Stop]:
    """The digits typed at ``prompt``, then ``*`` once it shows them.

    ``shows`` is how the prompt displays the digits, when not as typed.
    """
    return [
        Stop(prompt, digits),
        Stop(prompt, "*", showing=digits if shows is None else shows, accepts=True),
    ]


def stop_keys(stops: Sequence[Stop]) -> str:
    """Every key the walk can type, an accepting ``*`` included."""
    return "".join(stop.keys for stop in stops)


class PromptNotSeen(Exception):
    """The panel did not show the prompt the walk waits for."""

    def __init__(self, expected: str, seen: KeypadDisplay | None, *, timed_out: bool):
        super().__init__(expected)
        self.expected = expected
        self.seen = seen
        self.timed_out = timed_out


type DisplaySource = Callable[[float], Awaitable[KeypadDisplay | None]]
"""Waits up to the given seconds for the next display; None when none came."""

type KeyTyper = Callable[[str], Awaitable[None]]


class _Walk:
    def __init__(self, next_display: DisplaySource) -> None:
        self._next_display = next_display
        self.last: KeypadDisplay | None = None

    async def wait(
        self,
        candidates: Sequence[Stop],
        tolerated: Sequence[Stop],
        seconds: float,
    ) -> Stop:
        """The first candidate a display reaches.

        A display of a tolerated stop's prompt, whatever it shows, is the panel
        still at it (a refresh, a blinking cursor, a digit going in) and is
        passed over. Any other display raises, as does silence for ``seconds``.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + seconds
        while True:
            remaining = deadline - loop.time()
            display = await self._next_display(remaining) if remaining > 0 else None
            if display is None:
                raise PromptNotSeen(candidates[0].describe(), self.last, timed_out=True)
            self.last = display
            for candidate in candidates:
                if candidate.reached_by(display):
                    return candidate
            if not any(stop.prompt.shown(display) is not None for stop in tolerated):
                raise PromptNotSeen(candidates[0].describe(), display, timed_out=False)


async def walk_prompts(
    stops: Sequence[Stop],
    type_keys: KeyTyper,
    next_display: DisplaySource,
    *,
    timeout: float,
) -> None:
    """Type each stop's keys once its prompt shows, ending at the last stop.

    ``stops[0]`` is the prompt showing when the walk begins; the last stop has
    no keys and is where the walk ends. ``timeout`` bounds each wait for the
    next prompt. Raises PromptNotSeen, with nothing more typed, when the panel
    shows anything else or goes quiet.
    """
    walk = _Walk(next_display)
    index = 0
    while index < len(stops) - 1:
        stop = stops[index]
        await type_keys(stop.keys)
        candidates = [stops[index + 1]]
        if candidates[0].accepts:
            # Digits that moved the panel on by themselves: its * is not typed.
            candidates.append(stops[index + 2])
        reached = await walk.wait(candidates, [stop, candidates[0]], timeout)
        index += 1 + candidates.index(reached)
