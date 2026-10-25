"""Global test guard: no outbound network from any test (docs/PHASE_ACCEPTANCE.md P1-09)."""

import os
import socket

import pytest

_real_connect = socket.socket.connect


@pytest.fixture(autouse=True)
def _no_outbound_network(monkeypatch):
    if os.environ.get("INTERNPILOT_HOSTED_DSN"):
        yield  # hosted validation deliberately talks to the owner's disposable Supabase project
        return

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise RuntimeError(f"outbound network blocked in tests: {host}")
        return _real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    yield
