"""P4.4 G-C3 and G-D: the deployment sequence (db/release/sequence.json), the validator phases' refusals before any
connection, and the G-D helpers that need no database. Offline."""

from __future__ import annotations

import io
import json
import re
import shutil
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from internpilot import dbcheck, privileges, release

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import staging_validate as sv


def test_the_manifest_is_sound_and_pins_every_source():
    assert release.problems() == []


def test_deployment_order_is_baseline_then_009_then_007_and_versions_name_the_order_not_the_proposal():
    m = release.load()
    seq = m["sequence"]
    assert [e.id for e in seq] == ["001", "002", "003", "004", "005", "006", "009", "007"]
    assert [e.filename for e in seq[:6]] == list(dbcheck.APPLIED_MIGRATIONS)       # 001-006 unchanged
    assert seq[6].filename == "20261121090000_009_least_privilege.sql"
    assert seq[6].version > seq[5].version                                          # 009 after 006
    assert re.fullmatch(r"\d{14}_007_internpilot2_pipeline\.sql", seq[7].filename)
    assert seq[7].version > seq[6].version                                          # 007 after 009: the CLI refuses otherwise
    assert dbcheck.staged_007_name() == seq[7].filename                             # the validator stages 007 under this name
    assert [e.id for e in m["planned"]] == ["008"]                                  # version assigned on approval
    assert [e.id for e in m["reverts"]] == ["009_rollback", "007_rollback"]         # a revert's version is chosen when needed
    assert all(e.version is None for e in m["planned"] + m["reverts"])
    for e in m["planned"]:
        later = e.with_version("20270101000000")
        assert later.filename > seq[-1].filename and re.fullmatch(r"\d{14}_\d{3}_[a-z0-9_]+\.sql", later.filename)


def test_a_007_version_that_sorts_before_009_makes_the_manifest_unsound():
    m = release.load()
    early = [e.with_version("20261120000000") if e.id == "007" else e for e in m["sequence"]]   # the G-A file name
    probs = release.problems({**m, "sequence": early})
    assert any("not strictly increasing" in x for x in probs)
    planned_with_version = {**m, "planned": [e.with_version("20270101000000") for e in m["planned"]]}
    assert any("assigned only on approval" in x for x in release.problems(planned_with_version))


def test_the_manifest_says_how_far_staging_is():
    raw = json.loads(release.MANIFEST.read_text(encoding="utf-8"))
    status = {e["id"]: e["status"] for e in raw["sequence"]}
    assert all(status[i].startswith("applied on staging") for i in ("001", "002", "003", "004", "005", "006", "009", "007"))
    assert "G-D" in status["007"] and "not applied to the live project" in status["007"]    # staging only (docs/v2/21)
    assert [e["id"] for e in raw["planned"]] == ["008"]                                      # 008 is still a proposal
    assert {e["id"]: e["reverts"] for e in raw["reverts"]} == {"009_rollback": "009", "007_rollback": "007"}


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


def test_the_g_d_push_folder_is_the_deployed_sequence_plus_007_and_a_revert_goes_after_it():
    entries = release.prefix("007")
    assert [e.id for e in entries] == ["001", "002", "003", "004", "005", "006", "009", "007"]
    work = release.stage(entries)
    try:
        files = sorted(p.name for p in work.rglob("*") if p.is_file())
        assert files == [e.filename for e in entries]                               # 009 present: the CLI needs it locally
        assert dbcheck.sha256_file(work / "supabase" / "migrations" / files[-1]) == release.entry("007").sha256
    finally:
        shutil.rmtree(work, ignore_errors=True)
    revert = release.entry("007_rollback")
    assert revert.sha256 == dbcheck.sha256_file(dbcheck.ROLLBACK_007)
    early, late = revert.with_version("20261123000000"), revert.with_version("20270101000000")
    with pytest.raises(ValueError):
        release.stage([*entries, early])                                            # a revert never sorts before 007
    work = release.stage([*entries, late])
    shutil.rmtree(work, ignore_errors=True)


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


@pytest.mark.parametrize("args, says", [
    (["--phase", "preflight-007"], "--expect-server-fingerprint"),
    (["--phase", "migrate-007"], "--expect-server-fingerprint"),
    (["--phase", "migrate-007", "--execute-007"], "--expect-server-fingerprint"),
    (["--phase", "validate-007"], "--expect-server-fingerprint"),
    (["--phase", "rehearse-rollback-007", "--rolled-back-ddl"], "--expect-server-fingerprint"),
    (["--phase", "revert-007", "--expect-server-fingerprint", "a" * 64], "--revert-version"),
    (["--phase", "preflight-007", "--expect-server-fingerprint", "a" * 64, "--execute-007"], "does not belong"),
    (["--phase", "privileges-009", "--expect-server-fingerprint", "a" * 64, "--execute-007"], "does not belong"),
    (["--phase", "migrate-007", "--expect-server-fingerprint", "a" * 64, "--rolled-back-ddl"], "does not belong"),
    (["--phase", "migrate-007", "--expect-server-fingerprint", "a" * 64, "--execute-revert-007"], "does not belong"),
    (["--phase", "validate-007", "--expect-server-fingerprint", "a" * 64, "--revert-version", "20270101000000"], "does not belong"),
    (["--phase", "revert-009", "--expect-server-fingerprint", "a" * 64, "--revert-version", "20270101000000",
      "--execute-revert-007"], "does not belong"),
])
def test_g_d_phases_refuse_bad_invocations_before_connecting(args, says, tmp_path, monkeypatch):
    def no_connect(*_a, **_k):
        raise AssertionError("a connection was attempted")

    monkeypatch.setattr(sv.psycopg, "connect", no_connect)
    rc, out = _run([*args, "--local-dsn", "host=localhost dbname=postgres", "--evidence-dir", str(tmp_path)])
    assert rc == 2 and says in out


def test_the_committed_rollback_rehearsal_is_gone():
    with pytest.raises(SystemExit):                                                 # argparse: no such option any more
        sv.main(["--phase", "rehearse-rollback-007", "--execute-rehearsal", "--local-dsn", "host=localhost dbname=postgres"])
    source = (REPO / "scripts" / "staging_validate.py").read_text(encoding="utf-8")
    assert '"repair"' in source and "migration repair" in source                    # still named only to forbid it
    assert not re.search(r'\[\s*"migration"\s*,\s*"repair"', source)                # and never passed to the CLI


def test_the_g_d_evidence_lookup_takes_only_a_passing_g_c3_execute_run(tmp_path):
    assert sv.recorded_009_evidence(tmp_path) == (None, "no passing G-C3 execute evidence found")
    good = {"phase": "privileges-009", "failed": 0, "cli_push_output": "Applying migration ...", "S0b_digest": "b" * 64,
            "snapshot_digest_after": "c" * 64}
    cases = {
        "privileges-009_20261121T095108Z.json": {k: v for k, v in good.items() if k not in ("cli_push_output", "S0b_digest")},  # dry run
        "privileges-009_20261121T095633Z.json": good,                                                                           # execute
        "privileges-009_20261121T100000Z.json": {**good, "failed": 1},                                                          # a later failed run
        "privileges-009_20261121T100500Z.json": {**good, "phase": "baseline"},
        "baseline_20261121T081856Z.json": good,                                                                                 # another phase's file
    }
    for name, body in cases.items():
        (tmp_path / name).write_text(json.dumps(body))
    (tmp_path / "privileges-009_20261121T101000Z.json").write_text("{not json")
    rec, source = sv.recorded_009_evidence(tmp_path)
    assert source == "privileges-009_20261121T095633Z.json" and rec == good


def test_the_g_d_plan_names_exactly_what_007_adds():
    plan = sv.plan_007()
    assert plan["deployment_file"] == dbcheck.staged_007_name() and plan["sha256"] == release.entry("007").sha256
    assert (len(plan["tables"]), len(plan["functions"]), len(plan["trigger_functions"]), len(plan["triggers"]),
            len(plan["policies"])) == (6, 5, 2, 6, 6)
    assert plan["reference_rows"] == {"pipeline_transitions": dbcheck.transition_count()}
    grants = plan["grants"]
    assert len(grants) == 29 and grants == dbcheck.expected_007_grants()
    assert sum(g[0] == "table" and g[2:] == ["authenticated", "SELECT"] for g in grants) == 6
    assert sum(g[0] == "column" and g[2:] == ["service_role", "UPDATE"] for g in grants) == 11
    assert sorted(g[1] for g in grants if g[0] == "column" and g[3] == "SELECT") == [
        "public.opportunity_pipeline.job_id", "public.opportunity_pipeline.owner_id"]
    assert sum(g[0] == "function" for g in grants) == 10 and not any(g[2] in ("anon", "public") for g in grants)


def test_the_007_privilege_target_cannot_drift_from_the_validator_constants():
    assert set(privileges.PIPELINE_TABLES_007) == set(dbcheck.PIPELINE_TABLES)
    assert set(privileges.EVALUATION_COLUMNS_007) == set(dbcheck.EVALUATION_COLUMNS)
    assert set(privileges.PIPELINE_FUNCTIONS_007) == set(dbcheck.PIPELINE_FUNCTIONS)
    assert set(privileges.TRIGGER_FUNCTIONS_007) == set(dbcheck.TRIGGER_FUNCTIONS)
    t9, t7 = privileges.TARGET_009, privileges.TARGET_007
    assert t7["tables"]["service_role"] == t9["tables"]["service_role"]             # no table-level grant for service_role
    assert "anon" not in t7["tables"] and t7["functions"]["anon"] == ["is_owner()"]
    assert t7["sequences"] == {} and t7["schema"] == t9["schema"]
    extra = [c for c in t7["columns"] if c not in t9["columns"]]
    assert len(extra) == 13 and all(c[0] == "opportunity_pipeline" and c[2] == "service_role" for c in extra)
    assert not set(privileges.TRIGGER_FUNCTIONS_007) & {f for fs in t7["functions"].values() for f in fs}


def test_split_007_acl_separates_007_objects_and_keeps_a_grant_option_visible():
    acl = [["table", "public.jobs", "authenticated", "SELECT", False],
           ["table", "public.opportunity_pipeline", "authenticated", "SELECT", False],
           ["column", "public.opportunity_pipeline.score", "service_role", "UPDATE", True],
           ["column", "public.evidence_facts.claim", "authenticated", "UPDATE", False],
           ["function", "public.pipeline_transition(p_job uuid, p_to text, p_payload jsonb, p_key text)", "service_role", "EXECUTE", False],
           ["function", "public.is_owner()", "anon", "EXECUTE", False],
           ["sequence", "public.opportunity_events_seq_seq", "anon", "USAGE", False],
           ["sequence", "public.prior_opportunity_events_id_seq", "anon", "USAGE", False],
           ["default:r", "postgres", "anon", "TRUNCATE", False]]
    rest, seven = dbcheck.split_007_acl(acl)
    assert [r[1] for r in rest] == ["public.jobs", "public.evidence_facts.claim", "public.is_owner()",
                                    "public.prior_opportunity_events_id_seq", "postgres"]
    assert seven == sorted([["table", "public.opportunity_pipeline", "authenticated", "SELECT"],
                            ["column", "public.opportunity_pipeline.score", "service_role", "UPDATE WITH GRANT OPTION"],
                            ["function", "public.pipeline_transition", "service_role", "EXECUTE"],
                            ["sequence", "public.opportunity_events_seq_seq", "anon", "USAGE"]])


def test_plan_and_rollback_come_from_the_recorded_baseline():
    exp = json.loads((REPO / "agents/src/internpilot/data/baseline_001_006_2026.json").read_text())
    plan = sv.plan_009(exp["acl"])
    assert len(plan["granted"]) == 9 and all(r[2] == "authenticated" and r[3] == "SELECT" for r in plan["granted"])
    assert len(plan["revoked"]) == 233 and plan["unchanged"] == 77
    after = json.loads(sv.ACL_AFTER_009.read_text())
    assert sv.privileges.render_rollback_009(exp["acl"], after) == release.entry("009_rollback").path().read_text()
