"""P4.4 G-C3: the deployment sequence (db/release/sequence.json) and the G-C3 validator phases' refusals before any
connection. Offline; no database."""

from __future__ import annotations

import io
import json
import re
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from internpilot import dbcheck, release

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import staging_validate as sv


def test_the_manifest_is_sound_and_pins_every_source():
    assert release.problems() == []


def test_deployment_order_is_baseline_then_009_and_versions_name_the_order_not_the_proposal():
    m = release.load()
    seq = m["sequence"]
    assert [e.id for e in seq] == ["001", "002", "003", "004", "005", "006", "009"]
    assert [e.filename for e in seq[:6]] == list(dbcheck.APPLIED_MIGRATIONS)       # 001-006 unchanged
    assert seq[-1].filename == "20261121090000_009_least_privilege.sql"
    assert seq[-1].version > seq[-2].version                                        # after 006
    assert [e.id for e in m["planned"]] == ["007", "008"]                           # versions assigned on approval
    assert all(e.version is None for e in m["planned"] + m["reverts"])
    for e in m["planned"]:
        later = e.with_version("20261122000000")
        assert later.filename > seq[-1].filename and re.fullmatch(r"\d{14}_\d{3}_[a-z0-9_]+\.sql", later.filename)


def test_every_sequence_entry_pins_the_statements_the_cli_recorded():
    digests = release.statement_digests()
    assert set(digests) == {e.version for e in release.load()["sequence"]}
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in digests.values())


def test_the_push_folder_holds_exactly_the_requested_files_under_deployment_names():
    work = release.stage(release.prefix("009"))
    try:
        files = sorted(p.name for p in (work / "supabase" / "migrations").iterdir())
        assert files == [e.filename for e in release.prefix("009")]
        assert sorted(p.name for p in work.rglob("*") if p.is_file()) == files     # no seed, no config
        assert dbcheck.sha256_file(work / "supabase" / "migrations" / files[-1]) == release.entry("009").sha256
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with pytest.raises(ValueError):
        release.stage([release.entry("009"), *release.prefix("006")])               # out of order


def test_supabase_migrations_still_holds_only_001_to_006():
    assert sorted(p.name for p in (REPO / "supabase" / "migrations").glob("*.sql")) == list(dbcheck.APPLIED_MIGRATIONS)


def _run(args: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sv.main(args)
    return rc, buf.getvalue()


@pytest.mark.parametrize("args, says", [
    (["--phase", "privileges-009"], "--expect-server-fingerprint"),
    (["--phase", "revert-009", "--expect-server-fingerprint", "a" * 64], "--revert-version"),
    (["--phase", "baseline", "--expect-server-fingerprint", "a" * 64, "--execute-009"], "does not belong"),
    (["--phase", "privileges-009", "--expect-server-fingerprint", "a" * 64, "--revert-version", "20261121100000"], "does not belong"),
])
def test_g_c3_phases_refuse_bad_invocations_before_connecting(args, says, tmp_path, monkeypatch):
    def no_connect(*_a, **_k):
        raise AssertionError("a connection was attempted")

    monkeypatch.setattr(sv.psycopg, "connect", no_connect)
    rc, out = _run([*args, "--local-dsn", "host=localhost dbname=postgres", "--evidence-dir", str(tmp_path)])
    assert rc == 2 and says in out


def test_plan_and_rollback_come_from_the_recorded_baseline():
    exp = json.loads((REPO / "agents/src/internpilot/data/baseline_001_006_2026.json").read_text())
    plan = sv.plan_009(exp["acl"])
    assert len(plan["granted"]) == 9 and all(r[2] == "authenticated" and r[3] == "SELECT" for r in plan["granted"])
    assert len(plan["revoked"]) == 233 and plan["unchanged"] == 77
    after = json.loads(sv.ACL_AFTER_009.read_text())
    assert sv.privileges.render_rollback_009(exp["acl"], after) == release.entry("009_rollback").path().read_text()
