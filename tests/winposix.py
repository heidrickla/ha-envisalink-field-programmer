"""Let Home Assistant's pytest plugin load on Windows.

Load this with `-p tests.winposix` before the plugin imports fcntl and
resource. Tests use neither the runner lock nor a real descriptor limit.
On Windows asyncio also needs a local socket pair and a selector loop.
"""

from __future__ import annotations

import socket
import sys
from types import ModuleType
from typing import Any

_WINDOWS = sys.platform == "win32"


def _fcntl_module() -> ModuleType:
    """A fcntl with the two names Home Assistant's runner reads."""
    module = ModuleType("fcntl")
    module.LOCK_EX = 2  # type: ignore[attr-defined]
    module.LOCK_NB = 4  # type: ignore[attr-defined]

    def flock(fd: int, operation: int) -> None:
        """Windows has no flock; nothing under pytest takes the lock file."""

    module.flock = flock  # type: ignore[attr-defined]
    return module


def _resource_module() -> ModuleType:
    """A resource whose file descriptor limit is fixed and unchangeable."""
    module = ModuleType("resource")
    module.RLIMIT_NOFILE = 7  # type: ignore[attr-defined]

    def getrlimit(resource_id: int) -> tuple[int, int]:
        """Report a limit already high enough, so nothing tries to raise it."""
        return (sys.maxsize, sys.maxsize)

    def setrlimit(resource_id: int, limits: tuple[int, int]) -> None:
        """Windows has no per-process descriptor limit to set."""

    module.getrlimit = getrlimit  # type: ignore[attr-defined]
    module.setrlimit = setrlimit  # type: ignore[attr-defined]
    return module


def install_posix_modules() -> None:
    """Put the stand-ins in place before Home Assistant is imported."""
    if not _WINDOWS:
        return
    builders: dict[str, Any] = {"fcntl": _fcntl_module, "resource": _resource_module}
    for name, build in builders.items():
        if name not in sys.modules:
            sys.modules[name] = build()


def install_socketpair_escape() -> None:
    """Let `socket.socketpair()` through the harness's socket block.

    ProactorEventLoop builds its self-pipe from `socket.socketpair()`, which
    pytest-socket refuses because it is not a unix socket, so every test errors
    before it runs. Hand socketpair the real socket class for the length of
    that one call; every other socket stays blocked, here and on Linux CI.

    Idempotent: calling it twice leaves one wrapper.
    """
    if not _WINDOWS or getattr(socket.socketpair, "_winposix", False):
        return
    real_socket = socket.socket
    real_socketpair = socket.socketpair

    def _unguarded_socketpair(*args: Any, **kwargs: Any) -> Any:
        guarded = socket.socket
        socket.socket = real_socket  # type: ignore[misc]
        try:
            return real_socketpair(*args, **kwargs)
        finally:
            socket.socket = guarded  # type: ignore[misc]

    _unguarded_socketpair._winposix = True  # type: ignore[attr-defined]
    socket.socketpair = _unguarded_socketpair


if _WINDOWS:
    import asyncio

    def pytest_asyncio_loop_factories():
        """Use a selector loop for aiodns on Windows."""
        return {"selector": asyncio.SelectorEventLoop}


install_posix_modules()
install_socketpair_escape()
