"""Both suites exercise the real TCP client against a loopback panel."""

import pytest


@pytest.fixture(autouse=True)
def loopback_panel(request):
    """Allow local TCP even when Home Assistant's socket guard is loaded."""
    if request.config.pluginmanager.hasplugin("socket"):
        import pytest_socket

        request.getfixturevalue("socket_enabled")
        pytest_socket.socket_allow_hosts(["127.0.0.1"])
