#!/usr/bin/env python3
"""P4.4 G-D offline rehearsal: every G-D command of scripts/staging_validate.py, with the pinned Supabase CLI, on a
throwaway cluster built like the staging project after G-C3. Local only; never touches a hosted project.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/gd_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>] [--locale en_US.UTF-8]
                                      [--keep-evidence <empty or new folder>]

The cluster looks like staging as far as the commands can see: TLS with verify-full against a throwaway CA and a
password for TCP; the bootstrap superuser is supabase_admin; `postgres` is NOT a superuser (CREATEROLE, CREATEDB,
REPLICATION, BYPASSRLS, member of the three API roles), owns the database and runs every command, as on staging; the 24
default-privilege entries measured on staging, entry for entry.

Setup, through the commands the owner ran on staging: connect, marker (G-C1), baseline 001-006 (G-C2), privileges-009
with --execute-009 (G-C3). Then G-D:

A. entry: refusals (no fingerprint, another fingerprint, the G-C3 evidence missing, a change since G-C3), then
   preflight-007, which changes nothing
B. migrate-007 as a read-only dry run: exactly the 007 file pending, nothing changed
C. a push that fails before commit leaves nothing; then --execute-007 with every post-check; a repeat is refused;
   validate-007 gives the same result from the files written before the push
D. behaviour: every API role can do exactly the 009 + 007 matrix, tried statement by statement
E. rehearse-rollback-007: R1 only without the flag; with --rolled-back-ddl R2 and the re-apply check, nothing committed
F. revert-007: refusals, read-only dry run, then the roll-forward revert: back at S0b, with a true history

--allow-older-server: a server older than PostgreSQL 17 has no MAINTAIN privilege, so the staging measurements cannot
match it text for text. With this flag the script still drives every G-D command on such a server: the measured
defaults are used without MAINTAIN, the G-C2 expectation is regenerated on the cluster, and 009 is pushed through the
CLI directly, with its evidence written from the live database (the privileges-009 command compares with files that
were recorded on PostgreSQL 17). Such a run is a smoke test of the tooling, NOT the staging-like proof; the summary
says which of the two it was.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gc0_rehearsal as g0
import gc3_rehearsal as g3
import psycopg
import staging_validate as sv
from psycopg import sql

from internpilot import dbcheck, privileges, privprobe, rehearsal, release
from internpilot.targets import SUPABASE_CLI

STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}
ROLES = ("public", "anon", "authenticated", "service_role")


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


class Cluster:
    """initdb + pg_ctl. Bootstrap superuser supabase_admin; TCP needs TLS and a password (scram), as on staging; the
    Unix socket is trusted, for the rehearsal's own setup and its independent before/after measurements."""

    def __init__(self, pg_bin: Path, base: Path, locale: str):
        self.pg_bin, self.base, self.port, self.data = pg_bin, base, g0._free_port(), base / "data"
        pwfile = base / "su.pw"
        pwfile.write_text(secrets.token_urlsafe(18) + "\n")
        subprocess.run([str(pg_bin / "initdb"), "-D", str(self.data), "-U", "supabase_admin", "--auth-local=trust",
                        "--auth-host=scram-sha-256", f"--pwfile={pwfile}", "-E", "UTF8", f"--locale={locale}"],
                       check=True, capture_output=True)
        pwfile.unlink()
        (self.data / "pg_hba.conf").write_text("local all all trust\nhostssl all all 127.0.0.1/32 scram-sha-256\n"
                                               "hostssl all all ::1/128 scram-sha-256\n")
        opts = (f"-c listen_addresses=localhost -p {self.port} -k {base} -c ssl=on "
                f"-c ssl_cert_file={base / 'server.crt'} -c ssl_key_file={base / 'server.key'}")
        subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(self.data), "-o", opts, "-w", "-t", "30", "-l",
                        str(base / "server.log"), "start"], check=True, capture_output=True)

    def admin(self, db: str = "postgres") -> str:
        return f"host={self.base} port={self.port} user=supabase_admin dbname={db}"

    def owner(self, db: str = "postgres") -> str:
        return f"host={self.base} port={self.port} user=postgres dbname={db}"

    def url(self, password: str, db: str = "postgres") -> str:
        return (f"postgresql://postgres:{password}@localhost:{self.port}/{db}?sslmode=verify-full"
                f"&sslrootcert={self.base / 'ca.crt'}&gssencmode=disable")

    def stop(self) -> None:
        subprocess.run([str(self.pg_bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "stop"],
                       capture_output=True, check=False)


def _without_m(privs: str) -> str:
    out, i = [], 0
    while i < len(privs):
        if privs[i] == "m":
            i += 2 if privs[i + 1:i + 2] == "*" else 1
            continue
        out.append(privs[i])
        i += 1
    return "".join(out)


def without_maintain(measured: dict[str, Any]) -> dict[str, Any]:
    """The staging measurements as a server older than PostgreSQL 17 can hold them: no MAINTAIN ('m') on tables."""
    out: dict[str, Any] = json.loads(json.dumps(measured))

    def strip(acl: str) -> str:
        items = []
        for item in acl.strip("{}").split(","):
            grantee, rest = item.split("=", 1)
            privs, grantor = rest.split("/", 1)
            items.append(f"{grantee}={_without_m(privs)}/{grantor}")
        return "{" + ",".join(items) + "}"

    out["default_acl"] = [[r[0], r[1], r[2], strip(r[3]) if r[2] == "r" else r[3]] for r in out["default_acl"]]
    out["exposures_after_baseline"] = [e.replace(", 'MAINTAIN'", "") for e in out["exposures_after_baseline"]]
    return out


def staging_like(cl: Cluster, measured: dict[str, Any], password: str) -> None:
    """Roles, memberships and default privileges as measured on staging (as gc3_rehearsal builds them), with a password
    for postgres so the commands connect over TLS exactly as they do to the pooler."""
    acl = {(r[0], r[1], r[2]): r[3] for r in measured["default_acl"]}
    with psycopg.connect(cl.admin(), autocommit=True) as su:
        su.execute(sql.SQL("create role postgres login createrole createdb replication bypassrls password {}")
                   .format(sql.Literal(password)))
        su.execute("alter database postgres owner to postgres")
        su.execute('alter role postgres set search_path = "$user", public, extensions')
        su.execute("create role authenticator login noinherit")
        su.execute("create role supabase_auth_admin login noinherit createrole")
        su.execute("create role dashboard_user nologin createrole createdb replication")
        for s in ("graphql", "graphql_public", "realtime"):
            su.execute(f"create schema {s}")
    with psycopg.connect(cl.owner(), autocommit=True) as pg:
        for role in ("anon nologin", "authenticated nologin", "service_role nologin bypassrls"):
            pg.execute(f"create role {role}")
        for objtype in ("f", "r", "S"):                              # postgres's public entries, exactly as measured
            for stmt in g3.acl_statements("postgres", "public", objtype, acl[("postgres", "public", objtype)]):
                pg.execute(stmt)
        rehearsal.apply_stub(pg, "2026")                              # its own public default line is now a no-op
        for (role, schema, objtype), text in acl.items():
            if role == "postgres" and schema == "storage":
                for stmt in g3.acl_statements(role, schema, objtype, text):
                    pg.execute(stmt)
    with psycopg.connect(cl.admin(), autocommit=True) as su:
        for (role, schema, objtype), text in acl.items():
            if role != "postgres":
                for stmt in g3.acl_statements(role, schema, objtype, text):
                    su.execute(stmt)
        su.execute("grant anon, authenticated, service_role to postgres with inherit true, set true")
        su.execute("grant anon, authenticated, service_role to authenticator")


def state(dsn: str) -> dict[str, Any]:
    """What 'nothing changed' means here, measured by the rehearsal itself and not by the validator."""
    with psycopg.connect(dsn) as c:
        return {"whole": dbcheck.snapshot_digest(sv.connect_snapshot(c)),
                "inventory": dbcheck.snapshot_digest(sv._as_lists(dbcheck.catalogue_snapshot(c))),
                "acl": sorted(map(tuple, privileges.acl_snapshot(c))),
                "default_acl": sv.live_default_acl(c),
                "history": sv.history_with_digests(c),
                "outside": dbcheck.snapshot_digest(sv._as_lists(privprobe.outside_snapshot(c))),
                "rows": dbcheck.table_rows(c)}


def failed(ev: dict[str, Any] | None) -> list[str]:
    return [r["check"] for r in (ev or {}).get("results", []) if not r["ok"]]


def counts(ev: dict[str, Any] | None) -> str:
    e = ev or {}
    return f"{e.get('passed')} passed, {e.get('failed')} failed" + (f": {'; '.join(failed(e))[:240]}" if failed(e) else "")


def push_through_cli(url: str, entries: list[release.Entry]) -> tuple[int, str, list[str]]:
    work = release.stage(entries)
    try:
        code, out = sv.push(url, work, dry_run=True)
        pending = sv.parse_pending(out)
        if code == 0 and pending:
            code, out = sv.push(url, work, dry_run=False)
        return code, out, pending
    finally:
        shutil.rmtree(work, ignore_errors=True)


def rehearse(pg_bin: Path, locale: str, out_file: Path | None, allow_older: bool, keep: Path | None = None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    measured = sv.measured_2026()
    base = Path(tempfile.mkdtemp(prefix="gd-"))
    g0.make_pki(base)
    pw = secrets.token_urlsafe(18)
    cl = Cluster(pg_bin, base, locale)
    evd = base / "evidence"
    patched: list[tuple[str, Any]] = []

    def patch(name: str, value: Any) -> None:
        patched.append((name, getattr(sv, name)))
        setattr(sv, name, value)

    try:
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            row = su.execute("select current_setting('server_version'), current_setting('server_version_num')::int").fetchone()
            assert row is not None
            vtext, vnum = str(row[0]), int(row[1])
        faithful = vnum >= 170000
        if not faithful and not allow_older:
            print(f"this server is PostgreSQL {vtext}; the staging-like rehearsal needs PostgreSQL 17 "
                  "(--allow-older-server runs the smoke test of the tooling instead)")
            return 2
        EVIDENCE.update(server=vtext, locale=locale, staging_like=faithful, cli=SUPABASE_CLI,
                        mode="staging-like rehearsal" if faithful else "smoke test on an older server: NOT the staging-like proof")
        print(f"## {EVIDENCE['mode']} — PostgreSQL {vtext}, {locale}", flush=True)
        if not faithful:
            measured = without_maintain(measured)
            patch("measured_2026", lambda: measured)
            patch("PUBLIC_DEFAULTS_AFTER_009", "{postgres=arwdDxt/postgres}")
        staging_like(cl, measured, pw)
        if not faithful:                                  # the G-C2 expectation for this server, as --write-expected makes it
            with psycopg.connect(cl.admin(), autocommit=True) as su:
                su.execute("create database gd_expected owner postgres")
            with psycopg.connect(cl.owner("gd_expected"), autocommit=True) as c:
                expected = sv._as_lists(rehearsal.expected_baseline(c))
            with psycopg.connect(cl.admin(), autocommit=True) as su:
                su.execute("drop database gd_expected")
            patch("expected_baseline", lambda: expected)
        url, owner = cl.url(pw), cl.owner()
        local = ["--local-dsn", url, "--evidence-dir", str(evd)]

        # ---- setup: the G-B, G-C1, G-C2 and G-C3 commands, as on staging ----
        rc, out, ev = g0.run_validator(["--phase", "connect", *local])
        fp = (ev or {}).get("server_fingerprint_sha256") or ""
        g = ["--expect-server-fingerprint", fp]
        rc1, _, ev1 = g0.run_validator(["--phase", "bootstrap-marker", *local, *g, "--execute-bootstrap"])
        rc2, _, ev2 = g0.run_validator(["--phase", "baseline", *local, *g, "--execute-baseline"])
        if faithful:
            rc3, _, ev3 = g0.run_validator(["--phase", "privileges-009", *local, *g, "--execute-009"])
            how = "privileges-009 --execute-009: " + counts(ev3)
        else:
            rc3, cli_out, pending = push_through_cli(url, release.prefix("009"))
            rc3 = rc3 if pending == [release.entry("009").filename] else 1
            with psycopg.connect(owner) as c:
                (evd / f"privileges-009_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json").write_text(json.dumps({
                    "phase": "privileges-009", "passed": 0, "failed": 0, "results": [], "cli": SUPABASE_CLI,
                    "cli_push_output": cli_out.strip()[-4000:],
                    "snapshot_digest_after": dbcheck.snapshot_digest(sv.connect_snapshot(c)),
                    "S0b_digest": dbcheck.snapshot_digest(sv._as_lists(dbcheck.catalogue_snapshot(c))),
                    "written_by": "gd_rehearsal --allow-older-server: 009 pushed through the CLI, G-C3 not re-run here"}))
            how = "009 pushed through the CLI, evidence written from the live database (older server)"
        step("setup as on staging: connect, marker, baseline 001-006, then 009, all over verify-full with the pinned CLI",
             rc == 0 and rc1 == 0 and rc2 == 0 and rc3 == 0,
             f"connect {rc}; bootstrap {rc1} ({counts(ev1)}); baseline {rc2} ({counts(ev2)}); {how}")
        with psycopg.connect(owner) as c:
            who = c.execute("select current_user, (select rolsuper from pg_roles where rolname = current_user), "
                            "pg_get_userbyid((select datdba from pg_database where datname = current_database()))").fetchone()
            assert who is not None
            step("the commands run as postgres, which owns the database and is NOT a superuser (as on staging)",
                 tuple(who) == ("postgres", False, "postgres"), str(tuple(who)))
            step("after setup: the default-privilege entries equal the staging measurements after 009; grant model '009'; "
                 "history is 001-006 + 009 with the pinned statement digests",
                 sv.live_default_acl(c) == sv.expected_default_acl(True) and privileges.grant_model(c) == "009"
                 and [(v, d) for v, _, d in sv.history_with_digests(c)]
                 == [(e.version, release.statement_digests().get(str(e.version))) for e in release.prefix("009")],
                 f"{len(sv.live_default_acl(c))} entries")
        s_009 = state(owner)

        # ---- A. entry state and refusals ----
        rc, out, _ = g0.run_validator(["--phase", "preflight-007", *local])
        step("preflight-007 without --expect-server-fingerprint is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, "--expect-server-fingerprint", "1" * 64])
        step("preflight-007 with another server's fingerprint is refused", rc == 1 and "REFUSED" in out
             and "server fingerprint equals --expect-server-fingerprint" in failed(ev))
        hidden = base / "hidden"
        hidden.mkdir()
        for f in evd.glob("privileges-009_*.json"):
            f.rename(hidden / f.name)
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, *g])
        for f in hidden.iterdir():
            f.rename(evd / f.name)
        step("preflight-007 without the G-C3 execute evidence is refused; it never records the current state instead",
             rc == 1 and "REFUSED" in out and not (evd / sv.S0B_FILE).exists()
             and any("G-C3 execute evidence is in the evidence folder" in n for n in failed(ev)), counts(ev)[:160])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create table public.gd_drift (i int)")
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, *g])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("drop table public.gd_drift")
        step("preflight-007 after a change since G-C3 (one extra table) is refused; nothing was put on file",
             rc == 1 and "REFUSED" in out and not (evd / sv.S0B_FILE).exists()
             and any("nothing changed since G-C3" in n for n in failed(ev)), counts(ev)[:200])
        step("the change is undone: the database is exactly as G-C3 left it", state(owner) == s_009)
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, *g])
        files = [sv.S0B_FILE, sv.R0_FILE, sv.G_D_BEFORE_SNAPSHOT, sv.G_D_PLAN]
        step("preflight-007 passes on the state G-C3 left: read-only session, S0b, the record fingerprints, the "
             "whole-database snapshot and the plan are on file", rc == 0 and "this session is read-only" in out
             and all((evd / f).exists() for f in files), counts(ev))
        s0b_file = json.loads((evd / sv.S0B_FILE).read_text())
        step("S0b on file is the inventory the G-C3 evidence recorded, and preflight-007 changed nothing",
             dbcheck.snapshot_digest(s0b_file) == s_009["inventory"] and state(owner) == s_009)

        # ---- B. read-only dry run ----
        name = release.entry("007").filename
        rc, out, ev = g0.run_validator(["--phase", "migrate-007", *local, *g])
        e = ev or {}
        step(f"migrate-007 dry run: every check passes and the CLI lists exactly {name}", rc == 0
             and "read-only dry run only" in out and f"CLI dry run lists exactly one pending migration: {name}" in out, counts(ev))
        step("the dry run's session was read-only and nothing changed: history, inventory, exact grants, default "
             "privileges, everything outside public and the row counts are identical before and after",
             "dry run: this session is read-only" in out and state(owner) == s_009)
        step("the dry run states what 007 will add without executing it (6 tables, 5 + 2 functions, 6 triggers, 6 policies, "
             "29 grants, 51 reference rows)", e.get("plan_summary") == {"tables": 6, "functions": 5, "trigger_functions": 2,
                                                                       "triggers": 6, "policies": 6, "grants": 29,
                                                                       "reference_rows": 51}, str(e.get("plan_summary")))
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres set default_transaction_read_only = on")
        work = release.stage(release.prefix("007"))
        code, cli_out = sv.push(url, work, dry_run=True)
        shutil.rmtree(work, ignore_errors=True)
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres reset default_transaction_read_only")
        step("observation: the CLI's dry run also works when its own session is read-only by default (it writes nothing)",
             True, "yes" if code == 0 and sv.parse_pending(cli_out) == [name] else f"no (exit {code})")

        # ---- C. a failing push, then the real one ----
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres set lock_timeout = '3s'")
        with psycopg.connect(cl.admin()) as blocker:              # a writer on jobs: 007's foreign key has to wait for it
            blocker.execute("lock table public.jobs in row exclusive mode")
            rc, out, ev = g0.run_validator(["--phase", "migrate-007", *local, *g, "--execute-007"])
            blocker.rollback()
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres reset lock_timeout")
        step("a push that fails before commit leaves nothing: the server cancels 007 (lock timeout), the validator confirms "
             "history still ends at 009, no 007 object, grants unchanged, and stops", rc == 1 and "STOP: preserve this evidence" in out
             and any(n.startswith("supabase db push --yes exit 0") for n in failed(ev))
             and not any(n.startswith("nothing was committed") for n in failed(ev)) and state(owner) == s_009, counts(ev)[:200])
        rc, out, ev = g0.run_validator(["--phase", "migrate-007", *local, *g, "--execute-007"])
        e = ev or {}
        s_007 = state(owner)
        step("migrate-007 --execute-007: pushed through the CLI in one transaction; every post-check passes (history and "
             "digests, objects, exact grants, 009 matrix intact, S1 minus 007 = S0b, whole database, outside public, "
             "records, authorization as each role)", rc == 0 and "post-checks (after commit)" in out, counts(ev))
        v007, d007 = str(release.entry("007").version), release.statement_digests().get(str(release.entry("007").version))
        step("history records 007 under its approved version, and the statements the CLI stored equal the pinned digest",
             s_007["history"][-1] == (v007, "007_internpilot2_pipeline", d007) and s_007["history"][:-1] == s_009["history"],
             f"{v007} {str(d007)[:16]}…")
        rest, seven = dbcheck.split_007_acl(s_007["acl"])
        step("independently: grants on 001-006 objects and every default-privilege entry are exactly as before; 007 added "
             "exactly its 29 grants; everything outside public is unchanged; only the 51 reference rows exist",
             sorted(map(tuple, rest)) == s_009["acl"] and seven == dbcheck.expected_007_grants()
             and s_007["default_acl"] == s_009["default_acl"] and s_007["outside"] == s_009["outside"]
             and {t: n for t, n in s_007["rows"].items() if n} == {"pipeline_transitions": dbcheck.transition_count()})
        rc, out, ev = g0.run_validator(["--phase", "migrate-007", *local, *g, "--execute-007"])
        step("running migrate-007 again is refused (the database is no longer the state G-C3 left); nothing changed",
             rc == 1 and "REFUSED" in out and state(owner) == s_007)
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, *g])
        step("preflight-007 after 007 is refused as well", rc == 1 and "REFUSED" in out)
        rc, out, ev = g0.run_validator(["--phase", "validate-007", *local, *g])
        step("validate-007 (read-only) repeats every post-check from the files written before the push",
             rc == 0 and "this session is read-only" in out and state(owner) == s_007, counts(ev))
        moved = evd / sv.G_D_BEFORE_OUTSIDE
        moved.rename(hidden / moved.name)
        rc, out, ev = g0.run_validator(["--phase", "validate-007", *local, *g])
        (hidden / moved.name).rename(moved)
        step("validate-007 fails visibly when a file from before the push is missing (it never assumes 'unchanged')",
             rc == 1 and any("outside public" in n for n in failed(ev)), counts(ev)[:160])

        # ---- D. behaviour, statement by statement ----
        with psycopg.connect(owner) as c:
            diffs = {}
            for r in ROLES:
                observed = privprobe.probe(c, r)
                c.rollback()
                d = privprobe.compare(observed, privprobe.target_007(r, c)) + privprobe.compare(observed, privprobe.declared(c, r))
                c.rollback()
                if d or observed["lock_access_exclusive"] or any(observed["sequences"].values()):
                    diffs[r] = d[:3] or ["lock or sequence right"]
        step("after 007 every role can do exactly the 009 + 007 matrix (statement by statement, as a non-superuser owner); "
             "no lock, no sequence, no direct write", not diffs, str(diffs)[:240])

        # ---- E. rollback rehearsal ----
        rc, out, ev = g0.run_validator(["--phase", "rehearse-rollback-007", *local, *g])
        export = json.loads((evd / sv.R1_FILE).read_text()) if (evd / sv.R1_FILE).exists() else {}
        step("rehearse-rollback-007 without the flag: read-only, R1 export only (51 reference rows), no DDL",
             rc == 0 and "R1 only" in out and "R2 while the transaction is open" not in out
             and {t: len(v) for t, v in export.items() if v} == {"pipeline_transitions": dbcheck.transition_count()}
             and state(owner) == s_007, counts(ev))
        rc, out, ev = g0.run_validator(["--phase", "rehearse-rollback-007", *local, *g, "--rolled-back-ddl"])
        step("rehearse-rollback-007 --rolled-back-ddl: R2 (inventory = S0b while open) and the re-apply check (inventory = S1 "
             "while open) pass, and both transactions are rolled back: nothing changed, history included",
             rc == 0 and "R2 while the transaction is open" in out and "re-apply while the transaction is open" in out
             and state(owner) == s_007, counts(ev))

        # ---- F. roll-forward revert ----
        early, late = "20261122000000", str(int(v007) + 10000)
        rc, out, ev = g0.run_validator(["--phase", "revert-007", *local, *g])
        step("revert-007 without --revert-version is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, ev = g0.run_validator(["--phase", "revert-007", *local, *g, "--revert-version", early])
        step("revert-007 with a version earlier than an applied migration is refused", rc == 1 and state(owner) == s_007)
        rc, out, ev = g0.run_validator(["--phase", "revert-007", *local, *g, "--revert-version", late])
        step("revert-007 dry run: read-only, exactly the revert file pending, nothing changed",
             rc == 0 and "read-only dry run only" in out and state(owner) == s_007, counts(ev))
        rc, out, ev = g0.run_validator(["--phase", "revert-007", *local, *g, "--revert-version", late, "--execute-revert-007"])
        s_rev = state(owner)
        step("revert-007 --execute-revert-007: the compensating script pushed as a new migration; every post-check passes",
             rc == 0 and "post-checks (after commit)" in out, counts(ev))
        step("after the revert: inventory, exact grants, default privileges, everything outside public and the whole-database "
             "snapshot equal the state G-C3 left; no row anywhere; history keeps 007 and records its revert (no migration repair)",
             all(s_rev[k] == s_009[k] for k in ("whole", "inventory", "acl", "default_acl", "outside", "rows"))
             and [(v, n) for v, n, _ in s_rev["history"]] == [(v, n) for v, n, _ in s_007["history"]] + [(late, "007_rollback")])
        rc, out, ev = g0.run_validator(["--phase", "preflight-007", *local, *g])
        step("after a revert G-D does not simply start again: preflight-007 is refused (the history shows 007 and its revert), "
             "so the next step is the owner's decision", rc == 1 and "REFUSED" in out)
    finally:
        for attr, value in reversed(patched):
            setattr(sv, attr, value)
        if keep is not None and evd.exists():             # the validator's own evidence of this throwaway database
            shutil.copytree(evd, keep, dirs_exist_ok=True)
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS, "evidence": EVIDENCE,
               "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## {EVIDENCE.get('mode')}: {summary['passed']} passed, {summary['failed']} failed" + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--locale", default="en_US.UTF-8", help="cluster locale (staging sorts text like en_US.UTF-8)")
    ap.add_argument("--out", help="write the summary as JSON")
    ap.add_argument("--allow-older-server", action="store_true",
                    help="smoke-test the tooling on a server older than PostgreSQL 17 (not the staging-like proof)")
    ap.add_argument("--keep-evidence", help="copy the validator's evidence folder of this throwaway database here")
    a = ap.parse_args(argv)
    keep = Path(a.keep_evidence) if a.keep_evidence else None
    if keep is not None and keep.exists() and any(keep.iterdir()):
        print("--keep-evidence needs an empty or new folder")
        return 2
    return rehearse(Path(a.pg_bin), a.locale, Path(a.out) if a.out else None, a.allow_older_server, keep)


if __name__ == "__main__":
    sys.exit(main())
