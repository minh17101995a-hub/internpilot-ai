#!/usr/bin/env python3
"""P4.4 G-C3 offline rehearsal of the hosted procedure and of the deployment sequence, with the pinned Supabase CLI.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/gc3_sequence_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>] [--write-digests]

A throwaway PostgreSQL 17 cluster with TLS (verify-full against a throwaway CA) and, in each database, the Supabase stub
plus the 24 default-privilege entries measured on staging. Then:

A. The G-C3 commands of scripts/staging_validate.py, exactly as the owner will run them on staging: connect, marker,
   baseline 001-006 through the CLI, then privileges-009 as a read-only dry run (nothing changes, no GRANT or REVOKE
   runs), --execute-009, and the prepared recovery revert-009 (dry run, then execute).
B. The complete sequence 001-006 -> 009 -> 007 -> 008, each under its approved version: pushed one proposal at a time
   into one database and all at once into a fresh one; both end identical, every object has explicit least-privilege
   grants, and only the reviewed exposure remains.
C. The ordering rule: a file whose version is earlier than an applied one is refused by the CLI (no --include-all, no
   migration repair).

--write-digests records the SHA-256 of the statements the CLI stores for each sequence file in db/release/sequence.json
(the hosted preflight compares staging's history with them). Never touches a hosted project.
"""

from __future__ import annotations

import argparse
import json
import secrets
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gc0_rehearsal as g0
import gc3_rehearsal as g3
import psycopg
import staging_validate as sv

from internpilot import dbcheck, privileges, privprobe, rehearsal, release

STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def one(conn: Any, query: str, params: Any = None) -> Any:
    row = conn.execute(query, params).fetchone()
    assert row is not None
    return row[0]


def staging_like(conn: Any) -> None:
    """The stub plus the default privileges measured on staging, entry for entry (as superuser, one database)."""
    acl = {(r[0], r[1], r[2]): r[3] for r in sv.measured_2026()["default_acl"]}
    for r in ("supabase_admin", "supabase_auth_admin", "dashboard_user", "anon", "authenticated"):
        conn.execute(f"do $r$ begin create role {r} nologin; exception when duplicate_object then null; end $r$")
    conn.execute("do $r$ begin create role service_role nologin bypassrls; exception when duplicate_object then null; end $r$")
    for s in ("graphql", "graphql_public", "realtime"):
        conn.execute(f"create schema if not exists {s}")
    for objtype in ("f", "r", "S"):
        for stmt in g3.acl_statements("postgres", "public", objtype, acl[("postgres", "public", objtype)]):
            conn.execute(stmt)
    rehearsal.apply_stub(conn, "2026")
    for (role, schema, objtype), text in acl.items():
        if not (role == "postgres" and schema == "public"):
            for stmt in g3.acl_statements(role, schema, objtype, text):
                conn.execute(stmt)


def push_files(url: str, entries: list[release.Entry]) -> tuple[int, str, list[str]]:
    work = release.stage(entries)
    try:
        code, out = sv.push(url, work, dry_run=True)
        pending = sv.parse_pending(out)
        if code == 0 and pending:
            code, out = sv.push(url, work, dry_run=False)
        return code, out, pending
    finally:
        shutil.rmtree(work, ignore_errors=True)


def end_state(dsn: str) -> dict[str, Any]:
    with psycopg.connect(dsn) as c:
        return {"catalogue": dbcheck.catalogue_snapshot(c), "acl": sorted(map(tuple, privileges.acl_snapshot(c))),
                "default_acl": sv.live_default_acl(c), "history": sv.history_with_digests(c)}


def rehearse(pg_bin: Path, out_file: Path | None, write_digests: bool) -> int:
    base = Path(tempfile.mkdtemp(prefix="gc3seq-"))
    g0.make_pki(base)
    pw = secrets.token_urlsafe(18)
    tls = g0.Cluster(pg_bin, base, "tls", tls=True, password=pw)
    evd = base / "evidence"

    def url(db: str) -> str:
        return (f"postgresql://postgres:{pw}@localhost:{tls.port}/{db}?sslmode=verify-full&sslrootcert={base / 'ca.crt'}"
                "&gssencmode=disable")

    try:
        with psycopg.connect(tls.admin(), autocommit=True) as a:
            staging_like(a)
            for db in ("incremental", "fresh", "misorder"):
                a.execute(f"create database {db}")
        for db in ("incremental", "fresh", "misorder"):
            with psycopg.connect(tls.admin(db), autocommit=True) as a:
                staging_like(a)
        local = ["--local-dsn", url("postgres"), "--evidence-dir", str(evd)]

        # ---- A. the hosted G-C3 procedure, through the real validator commands ----
        rc, out, ev = g0.run_validator(["--phase", "connect", *local])
        fp = (ev or {}).get("server_fingerprint_sha256") or ""
        g = ["--expect-server-fingerprint", fp]
        rc1, _, _ = g0.run_validator(["--phase", "bootstrap-marker", *local, *g, "--execute-bootstrap"])
        rc2, out2, _ = g0.run_validator(["--phase", "baseline", *local, *g, "--execute-baseline"])
        step("setup as on staging: marker and baseline 001-006 through the pinned CLI over verify-full (G-C1, G-C2 commands)",
             rc == 0 and rc1 == 0 and rc2 == 0, f"connect {rc}, bootstrap {rc1}, baseline {rc2}")
        with psycopg.connect(tls.admin()) as c:
            hist = sv.history_with_digests(c)
            m = privileges.matrix(c)
            step("setup equals the staging measurements: 24 default-privilege entries text for text, the 55 exposures",
                 sv.live_default_acl(c) == sv.expected_default_acl(False)
                 and sorted(privileges.exposures(m)) == sorted(sv.measured_2026()["exposures_after_baseline"]))
        measured = {v: d for v, _, d in hist}
        if write_digests:
            raw = json.loads(release.MANIFEST.read_text(encoding="utf-8"))
            for e in raw["sequence"]:
                if e["version"] in measured:
                    e["cli_statements_sha256"] = measured[e["version"]]
            release.MANIFEST.write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8")
        pinned = release.statement_digests()
        step("the CLI's recorded statements for 001-006 equal the digests pinned in the manifest",
             all(pinned.get(v) == d for v, d in measured.items()) and len(measured) == 6, f"{len(measured)} measured")
        with psycopg.connect(tls.admin()) as c:
            acl0 = sorted(map(tuple, privileges.acl_snapshot(c)))
        rc, out, ev = g0.run_validator(["--phase", "privileges-009", *local, *g])
        e = ev or {}
        with psycopg.connect(tls.admin()) as c:
            acl1 = sorted(map(tuple, privileges.acl_snapshot(c)))
            hist1 = [v for v, _, _ in sv.history_with_digests(c)]
        EVIDENCE["dry_run_plan"] = e.get("plan_summary")
        step("privileges-009 dry run: every check passes, the CLI lists exactly the 009 file, and nothing changed",
             rc == 0 and "read-only dry run only" in out and acl1 == acl0 and hist1 == [x.version for x in release.prefix("006")],
             f"exit {rc}; {e.get('passed')} passed, {e.get('failed')} failed")
        step("the dry run's session was read-only and ran no GRANT or REVOKE (grants and history byte-identical before/after)",
             "this session is read-only" in out and acl1 == acl0)
        step("the dry run shows the plan without executing it (revoked/granted per role and privilege)",
             bool(e.get("plan_summary")) and (evd / "G-C3_plan_009.json").exists(), f"{len(e.get('plan_summary') or {})} lines")
        rc, out, ev = g0.run_validator(["--phase", "privileges-009", *local, *g, "--execute-009"])
        e = ev or {}
        with psycopg.connect(tls.admin()) as c:
            hist2 = sv.history_with_digests(c)
            ok_model = privileges.grant_model(c) == "009"
        step("privileges-009 --execute-009: pushed through the CLI, every post-check passes (matrix, grants, defaults, "
             "nothing outside public, authorization as each role)", rc == 0 and ok_model, f"exit {rc}; {e.get('passed')} passed, "
             f"{e.get('failed')} failed" + ("" if rc == 0 else " — " + "; ".join(r["check"] for r in e.get("results", []) if not r["ok"])[:300]))
        step("history now records 009 under its deployment version", [(v, n) for v, n, _ in hist2][-1:]
             == [(release.entry("009").version, "009_least_privilege")])
        if write_digests and hist2:
            raw = json.loads(release.MANIFEST.read_text(encoding="utf-8"))
            for x in raw["sequence"]:
                if x["version"] == hist2[-1][0]:
                    x["cli_statements_sha256"] = hist2[-1][2]
            release.MANIFEST.write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8")
        step("the CLI's recorded statements for 009 equal the pinned digest", release.statement_digests().get(hist2[-1][0]) == hist2[-1][2])
        rc, out, _ = g0.run_validator(["--phase", "privileges-009", *local, *g])
        step("running privileges-009 again is refused (the database is no longer the G-C2 baseline)", rc == 1 and "REFUSED" in out)
        rv = "20261121100000"
        rc, out, ev = g0.run_validator(["--phase", "revert-009", *local, *g, "--revert-version", rv])
        step("revert-009 dry run: exactly the revert file pending, nothing changed", rc == 0 and "read-only dry run only" in out, f"exit {rc}")
        rc, out, ev = g0.run_validator(["--phase", "revert-009", *local, *g, "--revert-version", rv, "--execute-revert-009"])
        e = ev or {}
        with psycopg.connect(tls.admin()) as c:
            acl3 = sorted(map(tuple, privileges.acl_snapshot(c)))
            d3 = sv.live_default_acl(c)
            h3 = [(v, n) for v, n, _ in sv.history_with_digests(c)]
        step("revert-009 --execute-revert-009: the G-C2 grants and all 24 default-privilege entries restored exactly; history "
             "records 009 then its revert (no migration repair)", rc == 0 and acl3 == acl0 and d3 == sv.expected_default_acl(False)
             and h3[-2:] == [(release.entry("009").version, "009_least_privilege"), (rv, "009_rollback")],
             f"exit {rc}; {e.get('passed')} passed, {e.get('failed')} failed")

        # ---- B. the complete future sequence, incremental and fresh ----
        seq = release.prefix("008")
        names = [x.filename for x in seq]
        ok, detail = True, []
        for n in (6, 7, 8, 9):
            code, out, pending = push_files(url("incremental"), seq[:n])
            want = names[:6] if n == 6 else [names[n - 1]]
            ok &= code == 0 and pending == want
            detail.append(f"{seq[n - 1].name.split('_')[0]}:{'ok' if code == 0 and pending == want else f'exit {code} {pending}'}")
        step("incremental: 001-006, then 009, then 007, then 008, each CLI dry run listing exactly the next file", ok, ", ".join(detail))
        code, out, pending = push_files(url("fresh"), seq)
        step("fresh database: the complete sequence in one push, in version order", code == 0 and pending == names, f"exit {code}")
        inc, fresh = end_state(url("incremental")), end_state(url("fresh"))
        v007 = str(release.entry("007").version)
        d007 = {v: d for v, _, d in inc["history"]}.get(v007)
        if write_digests and d007:
            raw = json.loads(release.MANIFEST.read_text(encoding="utf-8"))
            for x in raw["sequence"]:
                if x["version"] == v007:
                    x["cli_statements_sha256"] = d007
            release.MANIFEST.write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8")
        step("the CLI's recorded statements for 007, under its approved version, equal the pinned digest",
             d007 is not None and release.statement_digests().get(v007) == d007, f"{v007} {str(d007)[:16]}…")
        v008 = str(release.entry("008").version)
        d008 = {v: d for v, _, d in inc["history"]}.get(v008)
        if write_digests and d008:
            raw = json.loads(release.MANIFEST.read_text(encoding="utf-8"))
            for x in raw["sequence"]:
                if x["version"] == v008:
                    x["cli_statements_sha256"] = d008
            release.MANIFEST.write_text(json.dumps(raw, indent=1) + "\n", encoding="utf-8")
        step("the CLI's recorded statements for 008, under its approved version, equal the pinned digest",
             d008 is not None and release.statement_digests().get(v008) == d008, f"{v008} {str(d008)[:16]}…")
        step("incremental and fresh end identical: catalogue, exact grants, default privileges, history (versions, names, "
             "recorded statements)", inc == fresh)
        with psycopg.connect(url("fresh")) as c:
            m = privileges.matrix(c)
            ex = privileges.exposures(m)
            v7 = [n for n, ok7, _ in dbcheck.verify_007_privileges(c) if not ok7]
            f8 = {r: one(c, "select has_function_privilege(%s, 'public.reject_candidate_document(uuid,text)', 'execute')", (r,))
                  for r in ("public", "anon", "authenticated", "service_role")}
            limits = one(c, "select count(*) from storage.buckets where file_size_limit = 10485760")
            probes = {r: privprobe.compare(privprobe.probe(c, r), privprobe.declared(c, r)) for r in ("public", "anon", "authenticated", "service_role")}
            c.rollback()
            model = privileges.grant_model(c)
        step("after the full sequence only the reviewed exposure remains, for 001-006, 007 and 008 objects alike",
             ex == list(privileges.ACCEPTED_EXPOSURES_009), str(ex)[:200])
        step("007 objects have explicit least-privilege grants (verify_007_privileges all pass)", not v7, str(v7))
        step("008's reject_candidate_document() is executable by authenticated only; bucket limits in place",
             f8 == {"public": False, "anon": False, "authenticated": True, "service_role": False} and limits == 3, str(f8))
        step("observed privileges equal the catalogue for every role after the full sequence; grant model '009'",
             not any(probes.values()) and model == "009", str({k: v[:2] for k, v in probes.items() if v}))

        # ---- C. the ordering rule ----
        code, out, pending = push_files(url("misorder"), release.prefix("009"))
        early = release.entry("007").with_version("20261120000000")        # earlier than 009's version
        work = release.stage([*release.prefix("006"), early, release.entry("009")]) if early.filename < release.entry("009").filename else None
        code2, out2 = sv.push(url("misorder"), work, dry_run=True) if work else (0, "")
        if work:
            shutil.rmtree(work, ignore_errors=True)
        with psycopg.connect(url("misorder")) as c:
            h = [v for v, _, _ in sv.history_with_digests(c)]
        step("a file versioned before an applied migration is refused by the CLI (we never pass --include-all or repair)",
             code == 0 and code2 != 0 and h == [x.version for x in release.prefix("009")], (out2.strip().splitlines() or ["?"])[-1][:160])
    finally:
        tls.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed), "failed": len(failed), "steps": STEPS, "evidence": EVIDENCE}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## {summary['passed']} passed, {summary['failed']} failed" + (f": {failed}" if failed else ""))
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--out", help="write the summary as JSON")
    ap.add_argument("--write-digests", action="store_true", help="record the CLI statement digests in db/release/sequence.json")
    a = ap.parse_args(argv)
    return rehearse(Path(a.pg_bin), Path(a.out) if a.out else None, a.write_digests)


if __name__ == "__main__":
    sys.exit(main())
