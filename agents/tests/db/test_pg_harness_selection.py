"""The harness must pick the newest installed PostgreSQL >= 15 by asking the binaries, never by PATH order or path sort."""
from __future__ import annotations

import importlib.util
from pathlib import Path

# load tests/db/conftest.py by path (there is also tests/conftest.py, so a bare `import conftest` would be ambiguous)
_spec = importlib.util.spec_from_file_location("db_harness_conftest", Path(__file__).with_name("conftest.py"))
h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(h)


def _fake_bins(tmp_path: Path, versions: dict[str, str]) -> dict[str, Path]:
    out = {}
    for name, ver in versions.items():
        d = tmp_path / name / "bin"
        d.mkdir(parents=True)
        for exe in ("initdb", "pg_ctl"):
            p = d / exe
            p.write_text(f"#!/bin/sh\necho 'pg_ctl (PostgreSQL) {ver}'\n")
            p.chmod(0o755)
        out[name] = d
    return out


def test_newest_supported_server_wins_regardless_of_path_order(tmp_path, monkeypatch):
    bins = _fake_bins(tmp_path, {"old": "14.13", "mid": "15.8", "new": "16.4", "nine": "9.6.24"})
    monkeypatch.delenv("INTERNPILOT_PG_BIN", raising=False)
    monkeypatch.setattr(h.shutil, "which", lambda name: str(bins["old"] / name))  # an old server is first on PATH
    monkeypatch.setattr(h, "PG_BIN_GLOBS", (str(tmp_path / "*" / "bin"),))
    assert h._find_pg_bin() == bins["new"]
    assert [v for v, _ in h._pg_candidates()] == [16, 15, 14, 9]


def test_pin_overrides_discovery(tmp_path, monkeypatch):
    bins = _fake_bins(tmp_path, {"a": "16.4", "b": "17.2"})
    monkeypatch.setattr(h.shutil, "which", lambda name: None)
    monkeypatch.setattr(h, "PG_BIN_GLOBS", (str(tmp_path / "*" / "bin"),))
    monkeypatch.setenv("INTERNPILOT_PG_BIN", str(bins["a"]))
    assert h._find_pg_bin() == bins["a"]


def test_only_old_servers_skips_with_an_explanation(tmp_path, monkeypatch):
    import pytest
    _fake_bins(tmp_path, {"old": "14.13"})
    monkeypatch.delenv("INTERNPILOT_PG_BIN", raising=False)
    monkeypatch.setattr(h.shutil, "which", lambda name: None)
    monkeypatch.setattr(h, "PG_BIN_GLOBS", (str(tmp_path / "*" / "bin"),))
    with pytest.raises(pytest.skip.Exception, match="no PostgreSQL >= 15 found; installed servers: 14"):
        h._find_pg_bin()
