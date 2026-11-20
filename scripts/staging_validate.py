#!/usr/bin/env python3
"""P4.4 staging validator: migrations 001-006 and proposal 007 on the owner's DISPOSABLE Supabase project only.

    python3 scripts/staging_validate.py --staging-env private/internpilot2/staging/staging.env --phase connect
    ... --phase baseline                         # dry run: pending list must be exactly 001-006
    ... --phase baseline --execute-baseline      # only on the owner's instruction "EXECUTE STAGING BASELINE"
    ... --phase preflight-007
    ... --phase migrate-007                      # dry run: pending list must be exactly 007
    ... --phase migrate-007 --execute-007        # only on the owner's instruction "EXECUTE 007 ON STAGING"
    ... --phase validate-007
    ... --phase rehearse-rollback-007 [--execute-rehearsal]

Offline rehearsal (P4.4 G-A): `--local-dsn "host=127.0.0.1 port=<p> user=postgres dbname=<db>"` instead of
--staging-env runs the same phases against a throwaway PostgreSQL on this machine (Supabase stub schemas applied).

Safety (internpilot.targets): the target comes only from --staging-env (STAGING_* names, owner-approved, not on the
production denylist) or --local-dsn (this machine only, confirmed on the connection). The production env files are
never read for credentials. Before any write the database must prove what it is: empty before the baseline, carrying
the staging marker after it. The Supabase CLI is pinned. 007 is staged in a temporary project folder; supabase/migrations
is never changed. Never `db reset`, `migration repair`, `--include-all` or a force option. Output and evidence never
contain passwords, keys or connection strings.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

import psycopg

from internpilot import dbcheck
from internpilot.targets import (
    SUPABASE_CLI,
    SUPABASE_CLI_VERSION,
    LocalTarget,
    StagingTarget,
    TargetRefused,
    assert_local_connection,
    dsn_secrets,
    resolve_local,
    resolve_staging,
    scrub,
    staging_state,
    supabase_cli_env,
    verify_staging_connection,
    write_staging_marker,
)

RESULTS: list[tuple[str, bool, str]] = []
LINES: list[str] = []
SECRETS: list[str] = []
LOCAL_MARKER_REF = "localrehearsal000000"   # 20 chars; marks the throwaway rehearsal database, never a real project


def say(msg: str) -> None:
    msg = scrub(msg, SECRETS)
    LINES.append(msg)
    print(msg)


def check(name: str, ok: bool, detail: str = "") -> bool:
    detail = scrub(detail, SECRETS)
    RESULTS.append((name, bool(ok), detail))
    say(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


# ---- Supabase CLI (pinned) -------------------------------------------------------------------------------------------
def cli_base() -> list[str]:
    import os

    override = os.environ.get("INTERNPILOT_SUPABASE_CLI")   # a locally installed binary of the SAME pinned version
    return [override] if override else ["npx", SUPABASE_CLI]


def run_cli(args: list[str]) -> tuple[int, str]:
    try:
        r = subprocess.run(cli_base() + args, capture_output=True, text=True, timeout=900, check=False,
                           stdin=subprocess.DEVNULL, env=supabase_cli_env())
    except FileNotFoundError as e:
        return 127, str(e)
    return r.returncode, scrub((r.stdout or "") + (r.stderr or ""), SECRETS)


def cli_version_ok() -> bool:
    code, out = run_cli(["--version"])
    found = re.findall(r"\b\d+\.\d+\.\d+\b", out)
    return check(f"Supabase CLI is the pinned {SUPABASE_CLI_VERSION}", code == 0 and SUPABASE_CLI_VERSION in found, f"exit {code} reported {found[:1]}")


def push(dsn: str, workdir: Path, *, dry_run: bool) -> tuple[int, str]:
    args = ["db", "push", "--db-url", dsn, "--workdir", str(workdir)]
    args.append("--dry-run" if dry_run else "--yes")
    forbidden = {"reset", "repair", "--include-all", "--include-roles", "--include-seed", "--force", "-f"}
    assert not forbidden & set(args)
    return run_cli(args)


def parse_pending(out: str) -> list[str]:
    names: list[str] = []
    for line in out.splitlines():
        m = re.match(r"^\s*[•*-]\s*(\d{14}_[A-Za-z0-9_.-]+\.sql)\s*$", line)
        if m:
            names.append(m.group(1))
    return names


def staged_project(with_007: bool) -> Path:
    """A temporary Supabase project folder holding byte-identical copies of the applied migrations (and 007)."""
    tmp = Path(tempfile.mkdtemp(prefix="internpilot-staging-"))
    mig = tmp / "supabase" / "migrations"
    mig.mkdir(parents=True)
    for name in dbcheck.APPLIED_MIGRATIONS:
        shutil.copyfile(dbcheck.MIGRATIONS_DIR / name, mig / name)
        if dbcheck.sha256_file(mig / name) != dbcheck.sha256_file(dbcheck.MIGRATIONS_DIR / name):
            raise RuntimeError(f"staged copy of {name} differs")
    if with_007:
        shutil.copyfile(dbcheck.PROPOSAL_007, mig / dbcheck.STAGED_007_NAME)
    return tmp


# ---- evidence --------------------------------------------------------------------------------------------------------
class Evidence:
    def __init__(self, root: Path, phase: str):
        self.dir = root
        self.dir.mkdir(parents=True, exist_ok=True)
        self.phase = phase
        self.data: dict[str, Any] = {"phase": phase, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                     "cli": SUPABASE_CLI}

    def save_json(self, name: str, obj: Any) -> Path:
        p = self.dir / name
        p.write_text(scrub(json.dumps(obj, indent=1, default=str), SECRETS) + "\n", encoding="utf-8")
        return p

    def load_json(self, name: str) -> Any:
        p = self.dir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def finish(self) -> Path:
        self.data["results"] = [{"check": n, "ok": ok, "detail": d} for n, ok, d in RESULTS]
        self.data["passed"] = sum(1 for _, ok, _ in RESULTS if ok)
        self.data["failed"] = sum(1 for _, ok, _ in RESULTS if not ok)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        return self.save_json(f"{self.phase}_{stamp}.json", self.data)


def _as_lists(snap: Any) -> Any:
    return json.loads(json.dumps(snap, default=str))


# ---- target ----------------------------------------------------------------------------------------------------------
def resolve_target(a: argparse.Namespace) -> LocalTarget | StagingTarget:
    if a.staging_env and a.local_dsn:
        raise TargetRefused("give either --staging-env or --local-dsn, not both (ambiguous target)")
    if a.staging_env:
        t = resolve_staging(a.staging_env, ROOT)
        SECRETS.extend(t.secrets())
        return t
    if a.local_dsn:
        SECRETS.extend(dsn_secrets(a.local_dsn))
        return resolve_local(a.local_dsn)
    raise TargetRefused("no target: pass --staging-env <file> (disposable project) or --local-dsn <dsn> (rehearsal)")


def verify(conn: Any, target: LocalTarget | StagingTarget, expect: str) -> None:
    if isinstance(target, LocalTarget):
        assert_local_connection(conn)
        if expect == "empty":
            state, _ = staging_state(conn)
            if state != "empty":
                raise TargetRefused("the rehearsal database is not fresh (migrations or a marker already present)")
    else:
        verify_staging_connection(conn, target, expect="empty" if expect == "empty" else "marked")


def marker_target(target: LocalTarget | StagingTarget) -> StagingTarget:
    if isinstance(target, StagingTarget):
        return target
    return StagingTarget(LOCAL_MARKER_REF, target.identity, target.dsn, Path("/dev/null"))


# ---- phases ----------------------------------------------------------------------------------------------------------
def phase_connect(conn: Any, target: LocalTarget | StagingTarget) -> None:
    say(f"## connect — {target.label()}")
    ver = conn.execute("select current_setting('server_version_num')::int, current_setting('server_version')").fetchone()
    check("PostgreSQL 17 or later (the live project runs 17)" if isinstance(target, StagingTarget) else "PostgreSQL 16 or later",
          ver[0] >= (170000 if isinstance(target, StagingTarget) else 160000), str(ver[1]))
    state, info = staging_state(conn)
    check("the database identifies itself as empty (fresh project) or marked (this staging project)",
          state in ("empty", "marked") and (state != "marked" or info.get("marker_ref") in (getattr(target, "project_ref", None), LOCAL_MARKER_REF)),
          f"state={state} {info}")


def phase_baseline(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool) -> None:
    say("## baseline (001-006)")
    verify(conn, target, "empty")
    check("target verified as an empty, new database before any write", True, target.label())
    if not cli_version_ok():
        return
    work = staged_project(with_007=False)
    try:
        code, out = push(target.dsn, work, dry_run=True)
        pending = parse_pending(out)
        ok = check("dry run lists exactly the six applied migrations 001-006", code == 0 and pending == list(dbcheck.APPLIED_MIGRATIONS),
                   f"exit {code} pending={pending}")
        if not ok:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            say("  (dry run only; the owner's instruction 'EXECUTE STAGING BASELINE' is needed for --execute-baseline)")
            return
        code, out = push(target.dsn, work, dry_run=False)
        check("supabase db push --yes exit 0", code == 0, f"exit {code}")
        if code != 0:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    hist = dbcheck.migration_history(conn) or []
    check("migration history is exactly 001-006", hist == dbcheck.versions(dbcheck.APPLIED_MIGRATIONS), str(hist))
    tables = {r[0] for r in conn.execute("select tablename from pg_tables where schemaname = 'public'").fetchall()}
    check("application tables present", {"app_owner", "candidate_profiles", "candidate_documents", "jobs", "prior_opportunities"} <= tables, f"{len(tables)} tables")
    no_rls = conn.execute("select count(*) from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r' and not relrowsecurity").fetchone()[0]
    check("RLS enabled on every public table", no_rls == 0, f"{no_rls} without RLS")
    buckets = {r[0]: r[1] for r in conn.execute("select id, public from storage.buckets").fetchall()}
    check("three private buckets", {"candidate-originals", "tailored-resumes", "application-receipts"} <= set(buckets) and not any(buckets.values()), str(buckets))
    check(dbcheck.no_007_objects(conn)[0], *dbcheck.no_007_objects(conn)[1:])
    s0 = dbcheck.catalogue_snapshot(conn)
    ev.save_json("S0_catalogue.json", s0)
    ev.data["S0_digest"] = dbcheck.snapshot_digest(_as_lists(s0))
    write_staging_marker(conn, marker_target(target))
    state, info = staging_state(conn)
    check("staging marker written (the database now identifies itself as this staging project)", state == "marked", str(info))


def _preflight_checks(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> bool:
    verify(conn, target, "marked")
    ok = check("target verified on the connection (marker / this machine)", True, target.label())
    hist = dbcheck.migration_history(conn)
    ok &= check("migration history is exactly 001-006", hist == dbcheck.versions(dbcheck.APPLIED_MIGRATIONS), str(hist))
    name, good, detail = dbcheck.no_007_objects(conn)
    ok &= check(name, good, detail)
    bad = dbcheck.additive_violations(dbcheck.PROPOSAL_007.read_text(encoding="utf-8"))
    ok &= check("proposal 007 is additive (nothing existing is dropped, altered or deleted)", not bad, "; ".join(bad[:3]))
    s0 = ev.load_json("S0_catalogue.json")
    now = _as_lists(dbcheck.catalogue_snapshot(conn))
    if s0 is not None:
        diff = dbcheck.snapshot_diff(s0, now)
        ok &= check("catalogue unchanged since the baseline (S0)", not diff, "; ".join(diff[:3]))
    else:
        ev.save_json("S0_catalogue.json", now)
        say("  note: no S0 from a baseline run in this evidence folder; recorded the current catalogue as S0")
    ev.save_json("R0_records.json", dbcheck.records_fingerprint(conn))
    return ok


def phase_preflight_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> None:
    say("## preflight-007")
    _preflight_checks(conn, target, ev)


def phase_migrate_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool) -> None:
    say("## migrate-007")
    if not _preflight_checks(conn, target, ev) or not cli_version_ok():
        say("  push NOT attempted (preflight failed)")
        return
    work = staged_project(with_007=True)
    try:
        staged = work / "supabase" / "migrations" / dbcheck.STAGED_007_NAME
        if not check("staged 007 is byte-identical to db/proposals/007_internpilot2_pipeline.proposed.sql",
                     dbcheck.staged_copy_matches(staged), dbcheck.sha256_file(staged)[:16]):
            return
        code, out = push(target.dsn, work, dry_run=True)
        pending = parse_pending(out)
        if not check("dry run lists exactly one pending migration: 007", code == 0 and pending == [dbcheck.STAGED_007_NAME], f"exit {code} pending={pending}"):
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        if not execute:
            say("  (dry run only; the owner's instruction 'EXECUTE 007 ON STAGING' is needed for --execute-007)")
            return
        verify(conn, target, "marked")
        code, out = push(target.dsn, work, dry_run=False)
        check("supabase db push --yes exit 0", code == 0, f"exit {code}")
        if code != 0:
            say("    " + out.strip().replace("\n", "\n    ")[:1500])
            return
        code, out = push(target.dsn, work, dry_run=True)
        check("second dry run: nothing pending", code == 0 and parse_pending(out) == [], f"pending={parse_pending(out)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    phase_validate_007(conn, target, ev)


def phase_validate_007(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence) -> None:
    say("## validate-007")
    verify(conn, target, "marked")
    hist = dbcheck.migration_history(conn)
    check("migration history is exactly 001-007", hist == dbcheck.versions(list(dbcheck.APPLIED_MIGRATIONS) + [dbcheck.STAGED_007_NAME]), str(hist))
    for c in dbcheck.verify_007_schema(conn) + dbcheck.verify_007_privileges(conn) + [dbcheck.transitions_match_state_machine(conn)]:
        check(*c)
    s1 = _as_lists(dbcheck.catalogue_snapshot(conn))
    ev.save_json("S1_catalogue.json", s1)
    s0 = ev.load_json("S0_catalogue.json")
    if s0 is not None:
        diff = dbcheck.snapshot_diff(s0, dbcheck.without_007(s1))
        check("nothing outside 007 changed (S1 minus 007 objects equals S0)", not diff, "; ".join(diff[:3]))
    r0 = ev.load_json("R0_records.json")
    if r0 is not None:
        r1 = dbcheck.records_fingerprint(conn)
        changed = [t for t in r0 if r0[t] != r1.get(t)]
        check("existing candidate and application records unchanged", not changed, ", ".join(changed))


def phase_rehearse_rollback(conn: Any, target: LocalTarget | StagingTarget, ev: Evidence, execute: bool) -> None:
    say("## rehearse-rollback-007")
    verify(conn, target, "marked")
    s0, s1 = ev.load_json("S0_catalogue.json"), ev.load_json("S1_catalogue.json")
    if not check("S0 and S1 catalogue snapshots available (baseline and validate-007 ran)", s0 is not None and s1 is not None):
        return
    export = {t: [r[0] for r in conn.execute(f"select row_to_json(x) from public.{t} x").fetchall()] for t in dbcheck.PIPELINE_TABLES}
    ev.save_json("R1_export_007_tables.json", export)
    check("R1 export of the six 007 tables written", True, ", ".join(f"{t}={len(v)}" for t, v in export.items()))
    r_before = dbcheck.records_fingerprint(conn)
    submitted = conn.execute("select count(*) from public.opportunity_pipeline where state = 'SUBMITTED_USER_CONFIRMED'").fetchone()[0]
    with conn.transaction():
        if submitted:
            try:
                dbcheck.apply_sql(conn, dbcheck.ROLLBACK_007)
                check("R4 rollback refused while an owner-confirmed submission exists", False, "rollback ran")
            except psycopg.errors.ObjectNotInPrerequisiteState as e:
                check("R4 rollback refused while an owner-confirmed submission exists", "ROLLBACK_REFUSED" in str(e), str(e).splitlines()[0][:80])
            tx_rollback = True
        else:
            dbcheck.apply_sql(conn, dbcheck.ROLLBACK_007)
            diff = dbcheck.snapshot_diff(s0, _as_lists(dbcheck.catalogue_snapshot(conn)))
            check("R2 after the compensating script the catalogue equals S0", not diff, "; ".join(diff[:3]))
            r_after = dbcheck.records_fingerprint(conn)
            check("R2 existing records unchanged by the rollback", r_after == r_before, "")
            tx_rollback = not execute
            if not execute:
                say("  (rehearsal inside a transaction, rolled back; --execute-rehearsal commits R2 and runs R3)")
        if tx_rollback:
            raise _Rollback()
    # committed R2: re-apply 007 directly (the CLI history keeps its one 007 entry, which matches the end state)
    verify(conn, target, "marked")
    with conn.transaction():
        dbcheck.apply_sql(conn, dbcheck.PROPOSAL_007)
    diff = dbcheck.snapshot_diff(s1, _as_lists(dbcheck.catalogue_snapshot(conn)))
    check("R3 after re-applying 007 the catalogue equals S1", not diff, "; ".join(diff[:3]))
    check("R3 existing records unchanged", dbcheck.records_fingerprint(conn) == r_before, "")


class _Rollback(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--staging-env", help="explicit staging env file (STAGING_* names), owner-approved")
    ap.add_argument("--local-dsn", help="offline rehearsal against a throwaway PostgreSQL on this machine")
    ap.add_argument("--phase", required=True, choices=["connect", "baseline", "preflight-007", "migrate-007", "validate-007", "rehearse-rollback-007"])
    ap.add_argument("--execute-baseline", action="store_true", help="push 001-006 (owner's 'EXECUTE STAGING BASELINE')")
    ap.add_argument("--execute-007", action="store_true", help="push 007 (owner's 'EXECUTE 007 ON STAGING')")
    ap.add_argument("--execute-rehearsal", action="store_true", help="commit the rollback rehearsal and re-apply 007")
    ap.add_argument("--evidence-dir", default=str(ROOT / "private" / "internpilot2" / "staging_evidence"))
    a = ap.parse_args(argv)
    RESULTS.clear(); LINES.clear(); SECRETS.clear()
    say(f"# P4.4 staging validator — phase={a.phase} — {datetime.now().astimezone().isoformat(timespec='seconds')}")
    try:
        target = resolve_target(a)
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        return 2
    say(f"target: {target.label()}")
    ev = Evidence(Path(a.evidence_dir), a.phase)
    try:
        with psycopg.connect(target.dsn, autocommit=True, application_name="internpilot-staging-validate", connect_timeout=15) as conn:
            if a.phase == "connect":
                if isinstance(target, LocalTarget):
                    assert_local_connection(conn)
                phase_connect(conn, target)
            elif a.phase == "baseline":
                phase_baseline(conn, target, ev, a.execute_baseline)
            elif a.phase == "preflight-007":
                phase_preflight_007(conn, target, ev)
            elif a.phase == "migrate-007":
                phase_migrate_007(conn, target, ev, a.execute_007)
            elif a.phase == "validate-007":
                phase_validate_007(conn, target, ev)
            elif a.phase == "rehearse-rollback-007":
                try:
                    phase_rehearse_rollback(conn, target, ev, a.execute_rehearsal)
                except _Rollback:
                    pass
    except TargetRefused as e:
        say(f"REFUSED: {e}")
        ev.data["refused"] = str(e)
        ev.finish()
        return 2
    except psycopg.Error as e:
        check("database connection and statements", False, str(e).splitlines()[0][:160] if str(e) else type(e).__name__)
    out = ev.finish()
    failed = [n for n, ok, _ in RESULTS if not ok]
    say(f"## summary: {len(RESULTS) - len(failed)} passed, {len(failed)} failed" + (f" — {failed}" if failed else ""))
    say(f"evidence: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
