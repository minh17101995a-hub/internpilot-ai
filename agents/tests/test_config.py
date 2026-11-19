import pytest

from internpilot.config import Settings, load_settings


def test_defaults_are_safe(monkeypatch):
    for k in ("SUBMISSION_MODE", "WORKER_MODE", "MODEL_CALLS_ENABLED", "DAILY_APPLICATION_LIMIT"):
        monkeypatch.delenv(k, raising=False)
    s = load_settings()
    assert s.SUBMISSION_MODE == "disabled"
    assert s.WORKER_MODE == "dry_run"
    assert s.MODEL_CALLS_ENABLED is False
    assert s.DAILY_APPLICATION_LIMIT == 0
    assert "boards-api.greenhouse.io" in s.egress_allowlist


@pytest.mark.parametrize("mode", ["assisted", "permitted_browser", "authorized_api"])
def test_refuses_any_live_mode(monkeypatch, mode):
    monkeypatch.setenv("SUBMISSION_MODE", mode)
    with pytest.raises(RuntimeError, match="SUBMISSION_MODE must be 'disabled'"):
        load_settings()


def test_refuses_nonzero_application_limit(monkeypatch):
    monkeypatch.setenv("SUBMISSION_MODE", "disabled")
    monkeypatch.setenv("DAILY_APPLICATION_LIMIT", "1")
    with pytest.raises(RuntimeError, match="DAILY_APPLICATION_LIMIT"):
        load_settings()


def test_invalid_mode_rejected(monkeypatch):
    from pydantic import ValidationError

    monkeypatch.setenv("SUBMISSION_MODE", "yes")
    with pytest.raises(ValidationError):
        Settings()


def test_redacted_hides_secrets(monkeypatch):
    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-real")
    r = Settings().redacted()
    assert r["SUPABASE_DATABASE_URL"] == "<set>" and r["ANTHROPIC_API_KEY"] == "<set>"
    assert "sk-ant" not in repr(r) and "p@h" not in repr(r)


def test_network_guard_blocks_outbound():
    """Same result with or without DNS: the lookup is blocked before any resolver is asked."""
    import socket

    with pytest.raises(RuntimeError, match="outbound network blocked in tests: name lookup of example.org"):
        socket.create_connection(("example.org", 443), timeout=1)
    with pytest.raises(RuntimeError, match="outbound network blocked in tests: 192.0.2.1"):    # TEST-NET-1, no lookup
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    assert socket.getaddrinfo("127.0.0.1", 5432)                                                 # local stays allowed
