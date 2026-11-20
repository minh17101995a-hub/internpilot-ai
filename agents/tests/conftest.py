"""Global test guard: no outbound network from any test (docs/PHASE_ACCEPTANCE.md P1-09).

Both steps are blocked: name lookups (DNS is itself outbound traffic) and connections. Blocking the lookup also makes the
result the same with or without a resolver, so the offline suite is reproducible (P4.1).

Hosted mode (P4.4 G-A, G-B): only the owner's approved, disposable staging project can be reached, named twice by
INTERNPILOT_STAGING_ENV (an explicit staging env file) and INTERNPILOT_STAGING_REF (its project ref), and checked by
`internpilot.targets` before the session starts. A bare INTERNPILOT_HOSTED_DSN, a missing or different ref, a production
identifier, an unapproved or changed target ends the session with exit code 4 before any test runs. Even then only the
staging hosts are reachable; every other host stays blocked.
"""

import ipaddress
import os
import socket
from pathlib import Path

import pytest

_real_connect = socket.socket.connect
_real_getaddrinfo = socket.getaddrinfo
_LOCAL = ("127.0.0.1", "::1", "localhost")
_REPO = Path(__file__).resolve().parents[2]
STAGING: dict[str, object] = {"target": None, "hosts": set(), "ips": set()}


def resolve_hosted_target():
    """None in the normal offline run. In hosted mode, the verified StagingTarget, or the session ends (exit code 4)."""
    env_path = os.environ.get("INTERNPILOT_STAGING_ENV")
    legacy = os.environ.get("INTERNPILOT_HOSTED_DSN")
    if not env_path and not legacy:
        return None
    from internpilot.targets import TargetRefused, encode_db_url, resolve_staging

    if legacy and not env_path:
        pytest.exit("REFUSED: INTERNPILOT_HOSTED_DSN alone is not accepted; set INTERNPILOT_STAGING_ENV to the "
                    "owner-approved staging env file (docs/v2/11_P44_GATE_A_REPORT.md)", returncode=4)
    try:
        target = resolve_staging(env_path, _REPO, expect_ref=os.environ.get("INTERNPILOT_STAGING_REF"))
    except TargetRefused as e:
        pytest.exit(f"REFUSED: {e}", returncode=4)
    if legacy and encode_db_url(legacy) != target.dsn:
        pytest.exit("REFUSED: INTERNPILOT_HOSTED_DSN differs from the approved staging target", returncode=4)
    return target


def pytest_configure(config):
    target = resolve_hosted_target()
    STAGING["target"] = target
    config._internpilot_staging_target = target   # read by the database harness (tests/db/conftest.py)
    if target is not None:
        hosts = {target.identity.host}
        if target.api_url:
            from urllib.parse import urlsplit

            hosts.add(urlsplit(target.api_url).hostname)
        STAGING["hosts"] = {h for h in hosts if h}


def _ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]").split("%")[0])
        return True
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _no_outbound_network(monkeypatch):
    allowed_hosts: set = STAGING["hosts"]  # type: ignore[assignment]   # empty unless hosted mode was verified
    allowed_ips: set = STAGING["ips"]      # type: ignore[assignment]

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in _LOCAL and host not in allowed_ips:
            raise RuntimeError(f"outbound network blocked in tests: {host}")
        return _real_connect(self, address)

    def guarded_lookup(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name in (None, "") or name in _LOCAL or _ip_literal(name):
            return _real_getaddrinfo(host, *args, **kwargs)        # no resolver involved
        if name in allowed_hosts:                                  # hosted mode: the verified staging hosts only
            res = _real_getaddrinfo(host, *args, **kwargs)
            allowed_ips.update(r[4][0] for r in res)
            return res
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
