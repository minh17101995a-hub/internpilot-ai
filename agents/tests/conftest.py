"""Global test guard: no outbound network from any test (docs/PHASE_ACCEPTANCE.md P1-09).

Both steps are blocked: name lookups (DNS is itself outbound traffic) and connections. Blocking the lookup also makes the
result the same with or without a resolver, so the offline suite is reproducible (P4.1).
"""

import ipaddress
import os
import socket

import pytest

_real_connect = socket.socket.connect
_real_getaddrinfo = socket.getaddrinfo
_LOCAL = ("127.0.0.1", "::1", "localhost")


def _ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]").split("%")[0])
        return True
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _no_outbound_network(monkeypatch):
    if os.environ.get("INTERNPILOT_HOSTED_DSN"):
        yield  # hosted validation deliberately talks to the owner's disposable Supabase project
        return

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in _LOCAL:
            raise RuntimeError(f"outbound network blocked in tests: {host}")
        return _real_connect(self, address)

    def guarded_lookup(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name in (None, "") or name in _LOCAL or _ip_literal(name):
            return _real_getaddrinfo(host, *args, **kwargs)        # no resolver involved
        raise RuntimeError(f"outbound network blocked in tests: name lookup of {name}")

    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_lookup)
    yield


# ---- InternPilot 2.0 shared fixtures: a fictional candidate (no real person, no real posting) ----------------------
import json as _json  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

_V2 = _Path(__file__).parent


@pytest.fixture(scope="session")
def v2_registry():
    from internpilot.cv.registry import load_registry

    return load_registry(_V2 / "cv" / "fixtures" / "registry_synthetic.json")


@pytest.fixture(scope="session")
def v2_profile():
    from internpilot.screening.profile import load_profile

    return load_profile(_V2 / "fixtures_v2" / "profile_synthetic.json")


@pytest.fixture(scope="session")
def v2_evidence(v2_profile, v2_registry):
    return v2_profile.evidence(v2_registry)


@pytest.fixture(scope="session")
def v2_cases():
    return {c["id"]: c for c in _json.loads((_V2 / "regression" / "cases.json").read_text(encoding="utf-8"))["cases"]}
