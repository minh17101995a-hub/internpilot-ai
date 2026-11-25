#!/usr/bin/env python3
"""P4.4 G-C0 offline rehearsal of G-C1 (marker bootstrap) and G-C2 (baseline 001-006). Local only, nothing hosted.

    INTERNPILOT_SUPABASE_CLI=<path to the pinned supabase 2.122.0 binary> \\
      python3 scripts/gc0_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>]
    python3 scripts/gc0_rehearsal.py --pg-bin <dir> --write-expected     # regenerate the recorded expectations

A throwaway PostgreSQL cluster is started on this machine with TLS (a throwaway CA and a certificate for "localhost")
and password authentication, the Supabase stub is applied in the 2026 profile (the staging project's measured default
privileges), and the real commands of scripts/staging_validate.py run against it, the baseline through the pinned
Supabase CLI with sslmode=verify-full, exactly as the hosted commands in docs/v2/13 will. Then the failure, resume and
TLS cases, and the refusals that must happen before any connection. Prints a summary; never touches a hosted project
(the pre-connection refusals run with database connections disabled in-process).
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import psycopg
from internpilot import dbcheck, privileges, rehearsal

STEPS: list[dict[str, Any]] = []


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ssl(cwd: Path, *args: str) -> None:
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)


def make_pki(d: Path) -> None:
    for ca in ("ca", "other"):
        _ssl(d, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN=Rehearsal {ca} CA",
             "-keyout", f"{ca}.key", "-out", f"{ca}.crt")
    _ssl(d, "req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-keyout", "server.key", "-out", "server.csr")
    (d / "server.ext").write_text("subjectAltName=DNS:localhost\n")
    _ssl(d, "x509", "-req", "-in", "server.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2",
         "-extfile", "server.ext", "-out", "server.crt")
    (d / "server.key").chmod(0o600)


class Cluster:
    """initdb + pg_ctl: TLS and scram for TCP when `tls`, trust over the Unix socket for the admin connection."""

    def __init__(self, pg_bin: Path, base: Path, name: str, *, tls: bool, password: str):
        self.pg_bin, self.base, self.port = pg_bin, base, _free_port()
        self.data = base / name
        pwfile = base / f"{name}.pw"
        pwfile.write_text(password + "\n")
        subprocess.run([str(pg_bin / "initdb"), "-D", str(self.data), "-U", "postgres", "--auth-local=trust",
                        "--auth-host=scram-sha-256", f"--pwfile={pwfile}", "-E", "UTF8"], check=True, capture_output=True)
        pwfile.unlink()
        opts = f"-c listen_addresses=localhost -p {self.port} -k {base}"
        if tls:
            opts += f" -c ssl=on -c ssl_cert_file={base / 'server.crt'} -c ssl_key_file={base / 'server.key'}"
            hba = self.data / "pg_hba.conf"
            hba.write_text("local all all trust\nhostssl all all 127.0.0.1/32 scram-sha-256\n"
                           "hostssl all all ::1/128 scram-sha-256\n")
        subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(self.data), "-o", opts, "-w", "-t", "30", "-l",
                        str(self.data / "server.log"), "start"], check=True, capture_output=True)

    def admin(self, db: str = "postgres") -> str:
        return f"host={self.base} port={self.port} user=postgres dbname={db}"

    def stop(self) -> None:
        subprocess.run([str(self.pg_bin / "pg_ctl"), "-D", str(self.data), "-m", "immediate", "stop"],
                       capture_output=True, check=False)


def run_validator(args: list[str]) -> tuple[int, str, dict[str, Any] | None]:
    import staging_validate as sv

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = sv.main(args)
    out = buf.getvalue()
    ev_dir = Path(args[args.index("--evidence-dir") + 1]) if "--evidence-dir" in args else None
    ev = None
    if ev_dir and ev_dir.exists():
        files = sorted(ev_dir.glob("*.json"), key=lambda p: p.stat().st_mtime)
        ev = json.loads(files[-1].read_text()) if files else None
    return rc, out, ev


def cli(args: list[str], env_extra: dict[str, str] | None = None) -> tuple[int, str]:
    from internpilot.targets import supabase_cli_env

    env = supabase_cli_env()
    env.update(env_extra or {})
    r = subprocess.run([os.environ["INTERNPILOT_SUPABASE_CLI"], *args], capture_output=True, text=True, timeout=300,
                       stdin=subprocess.DEVNULL, env=env, check=False)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def staged(files: list[Path], fail_at: str | None = None) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="gc0-staged-"))
    mig = tmp / "supabase" / "migrations"
    mig.mkdir(parents=True)
    for f in files:
        text = f.read_text(encoding="utf-8")
        if fail_at and f.name == fail_at:      # rehearsal only: the same file, made to fail at its very end
            text += "\nselect 1 / 0;  -- G-C0 rehearsal: simulated failure\n"
        (mig / f.name).write_text(text, encoding="utf-8")
    return tmp


def write_expected(pg_bin: Path) -> int:
    base = Path(tempfile.mkdtemp(prefix="gc0-exp-"))
    cl = Cluster(pg_bin, base, "data", tls=False, password=secrets.token_urlsafe(18))
    try:
        with psycopg.connect(cl.admin(), autocommit=True) as a:
            a.execute("create database exp")
        with psycopg.connect(cl.admin("exp"), autocommit=True) as c:
            exp = rehearsal.expected_baseline(c)
            before = privileges.acl_snapshot(c)
            c.execute((ROOT / "db/proposals/009_least_privilege.proposed.sql").read_text(encoding="utf-8"))
            after = privileges.acl_snapshot(c)
        rehearsal.EXPECTED_BASELINE.write_text(json.dumps(exp, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        (ROOT / "db/proposals/009_rollback.proposed.sql").write_text(privileges.render_rollback_009(before, after),
                                                                     encoding="utf-8")
        print(f"wrote {rehearsal.EXPECTED_BASELINE.relative_to(ROOT)} and db/proposals/009_rollback.proposed.sql "
              f"(PostgreSQL {exp['server_major']})")
        return 0
    finally:
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)


def refusals_before_connecting(fp: str) -> None:
    """Hosted-shaped configurations that must be refused before any connection: production identifiers, a mismatched
    --expect-ref, a CA certificate altered after the owner's approval. psycopg.connect is disabled in-process."""
    import staging_validate as sv
    from internpilot import targets as t

    attempted: list[str] = []

    def no_connect(*_a: Any, **_k: Any) -> Any:
        attempted.append("connect")
        raise AssertionError("a connection was attempted")

    ref, prod, other = "stagstagstagstagstag", "prodprodprodprodprod", "otherotherotherother"
    host = "aws-0-ap-southeast-1.pooler.supabase.com"
    with tempfile.TemporaryDirectory(prefix="gc0-neg-") as d:
        root = Path(d)
        for sub in (".git", "agents", "supabase/migrations", "private/internpilot2/staging", "private/internpilot2/targets"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / ".gitignore").write_text("private/\n")
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        (root / t.DENYLIST_FILE).write_text(json.dumps({"project_refs": [prod], "hosts": []}))
        ca = root / "private/internpilot2/staging/supabase-ca.crt"
        ca.write_text("-----BEGIN CERTIFICATE-----\nMIIBrehearsalOnly\n-----END CERTIFICATE-----\n")

        def env(dsn_ref: str) -> Path:
            p = root / "private/internpilot2/staging/staging.env"
            p.write_text(f"STAGING_PROJECT_REF={ref}\nSTAGING_DATABASE_URL=postgresql://postgres.{dsn_ref}:pw-rehearsal@{host}"
                         f":5432/postgres?sslmode=verify-full\nSTAGING_SSLROOTCERT=private/internpilot2/staging/supabase-ca.crt\n")
            return p

        e = env(ref)
        t.write_approval(t.load_staging(e, root), root, confirm_ref=ref)
        control_orig = sv.psycopg.connect
        sv.psycopg.connect = no_connect
        common = ["--staging-env", str(e), "--expect-ref", ref, "--repo-root", str(root), "--evidence-dir", str(root / "ev")]
        try:
            try:
                run_validator([*common, "--phase", "connect"])
            except AssertionError:
                pass
            step("control: the unchanged approved configuration passes every pre-connection check (connection blocked here)",
                 attempted == ["connect"])
            attempted.clear()
            rc, out, _ = run_validator([*common, "--phase", "bootstrap-marker", "--expect-server-fingerprint", fp])
            step("refused before connecting: bootstrap with no passing read-only connect check recorded for this target",
                 rc == 2 and "no connection was opened" in out and not attempted, f"exit {rc}")
            (root / "ev").mkdir(exist_ok=True)
            (root / "ev" / "connect_20260101T000000Z.json").write_text(json.dumps({
                "phase": "connect", "passed": 16, "failed": 0, "read_only": True, "txid_assigned": None, "tls": True,
                "approved_identity": t.load_staging(e, root).identity.fingerprint(), "server_fingerprint_sha256": fp}))
            try:
                run_validator([*common, "--phase", "bootstrap-marker", "--expect-server-fingerprint", fp])
            except AssertionError:
                pass
            step("control: with a matching passing connect check recorded, the bootstrap passes every pre-connection check",
                 attempted == ["connect"])
            attempted.clear()
        finally:
            sv.psycopg.connect = control_orig
        cases = [("production project ref in the staging connection string", prod, ref),
                 ("--expect-ref names a different project", ref, other)]
        orig = sv.psycopg.connect
        sv.psycopg.connect = no_connect
        try:
            for name, dsn_ref, expect in cases:
                envfile = env(dsn_ref)                       # written right before its own run
                try:
                    rc, out, _ = run_validator(["--staging-env", str(envfile), "--expect-ref", expect, "--repo-root",
                                                str(root), "--phase", "bootstrap-marker", "--expect-server-fingerprint", fp,
                                                "--evidence-dir", str(root / "ev")])
                except AssertionError:
                    rc, out = -1, "a connection was attempted"
                step(f"refused before connecting: {name}", rc == 2 and "REFUSED" in out and not attempted, f"exit {rc}")
            env(ref)
            ca.write_text("-----BEGIN CERTIFICATE-----\nMIIBalteredAfterApproval\n-----END CERTIFICATE-----\n")
            try:
                rc, out, _ = run_validator(["--staging-env", str(e), "--expect-ref", ref, "--repo-root", str(root),
                                            "--phase", "bootstrap-marker", "--expect-server-fingerprint", fp,
                                            "--evidence-dir", str(root / "ev")])
            except AssertionError:
                rc, out = -1, "a connection was attempted"
            step("refused before connecting: CA certificate changed after the owner's approval",
                 rc == 2 and "REFUSED" in out and not attempted, f"exit {rc}")
        finally:
            sv.psycopg.connect = orig


def rehearse(pg_bin: Path, out_file: Path | None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    base = Path(tempfile.mkdtemp(prefix="gc0-rehearsal-"))
    pw = secrets.token_urlsafe(18)
    make_pki(base)
    tls = Cluster(pg_bin, base, "tls", tls=True, password=pw)
    plain = Cluster(pg_bin, base, "plain", tls=False, password=pw)
    evd = base / "evidence"
    try:
        with psycopg.connect(tls.admin(), autocommit=True) as a:
            rehearsal.apply_stub(a, "2026")
            a.execute("create database failcase")
        with psycopg.connect(tls.admin("failcase"), autocommit=True) as a:
            rehearsal.apply_stub(a, "2026")
        url = (f"postgresql://postgres:{pw}@localhost:{tls.port}/postgres?sslmode=verify-full&sslrootcert={base / 'ca.crt'}"
               "&gssencmode=disable")
        url_fail = url.replace(f":{tls.port}/postgres?", f":{tls.port}/failcase?")
        local = ["--local-dsn", url, "--evidence-dir", str(evd)]

        # ---- G-C1 ----
        rc, out, ev = run_validator(["--phase", "connect", *local])
        fp = (ev or {}).get("server_fingerprint_sha256") or ""
        step("connect (read-only): one READ ONLY transaction, nothing written, server fingerprint read",
             rc == 0 and len(fp) == 64 and (ev or {}).get("txid_assigned") is None, f"fingerprint {fp[:16]}…")
        g = ["--expect-server-fingerprint", fp]
        rc, out, ev = run_validator(["--phase", "bootstrap-marker", *local, *g])
        e = ev or {}
        nowrite = e.get("dry_run_no_write") or []
        step("bootstrap dry run: identity, isolation and emptiness checks pass; exact planned SQL shown",
             rc == 0 and not e.get("committed") and "dry run" in out and "create schema internpilot_env;" in out
             and fp in (e.get("planned_sql") or ""), f"{len(e.get('prechecks', []))} checks")
        step("bootstrap dry run wrote nothing (server: READ ONLY, same catalogue digest before/after, no transaction id)",
             len(nowrite) == 3 and all(c[1] for c in nowrite) and e.get("txid_assigned") is None
             and e.get("snapshot_digest_before") == e.get("snapshot_digest_after"),
             f"digest {str(e.get('snapshot_digest_after'))[:16]}…; unchanged since connect: {e.get('unchanged_since_connect_check')}")
        rc, out, ev = run_validator(["--phase", "bootstrap-marker", *local, *g, "--execute-bootstrap"])
        bid1 = (ev or {}).get("bootstrap_id")
        step("bootstrap execute: marker created in one transaction, post-checks pass", rc == 0 and bool(bid1), f"bootstrap id {bid1}")
        rc, out, ev = run_validator(["--phase", "bootstrap-marker", *local, *g, "--execute-bootstrap"])
        step("repeated bootstrap is refused (marker exists); nothing changed", rc == 1 and not (ev or {}).get("committed"))
        rc, out, ev = run_validator(["--phase", "rollback-marker", *local, *g, "--bootstrap-id", "00000000-0000-4000-8000-000000000000",
                                     "--execute-rollback"])
        step("rollback with another bootstrap id is refused", rc == 1 and not (ev or {}).get("committed"))
        rc, out, ev = run_validator(["--phase", "rollback-marker", *local, *g, "--bootstrap-id", str(bid1), "--execute-rollback"])
        step("rollback removes exactly this bootstrap's marker; the database is empty again", rc == 0 and (ev or {}).get("committed"))
        rc, out, ev = run_validator(["--phase", "bootstrap-marker", *local, "--expect-server-fingerprint", "0" * 64,
                                     "--execute-bootstrap"])
        step("bootstrap with a fingerprint not backed by the connect evidence is refused before connecting",
             rc == 2 and "no connection was opened" in out and not (ev or {}).get("committed"))
        rc, out, ev = run_validator(["--phase", "bootstrap-marker", *local, *g, "--execute-bootstrap"])
        bid = (ev or {}).get("bootstrap_id")
        step("bootstrap again after the rollback (new bootstrap id)", rc == 0 and bool(bid) and bid != bid1, f"{bid}")

        # ---- G-C2 ----
        rc, out, ev = run_validator(["--phase", "baseline", *local, "--expect-server-fingerprint", "1" * 64])
        step("baseline with a different server fingerprint is refused", rc == 1 and "REFUSED" in out)
        rc, out, ev = run_validator(["--phase", "baseline", *local, *g])
        step("baseline dry run through the pinned CLI over verify-full: exactly 001-006 pending", rc == 0 and "dry run only" in out)
        rc, out, ev = run_validator(["--phase", "baseline", *local, *g, "--execute-baseline"])
        failed = [r["check"] for r in (ev or {}).get("results", []) if not r["ok"]]
        step("baseline execute: push, second dry run empty, inventory/privileges/grants equal the rehearsal, marker intact",
             rc == 0 and not failed, f"{(ev or {}).get('passed')} checks passed" + (f"; failed: {failed}" if failed else ""))
        exposures = (ev or {}).get("known_exposures_until_009", [])
        rc, out, ev = run_validator(["--phase", "baseline", *local, *g])
        step("repeated baseline is refused (history present); nothing pushed", rc == 1 and "REFUSED" in out)
        work = staged(rehearsal.migration_files())
        code, cout = cli(["db", "push", "--db-url", url, "--workdir", str(work), "--dry-run"])
        step("CLI dry run after the baseline: nothing pending (idempotent)", code == 0 and "would push" not in cout.lower(), f"exit {code}")
        rc, out, ev = run_validator(["--phase", "preflight-007", *local, *g])
        step("preflight-007 is refused on the bare baseline: since G-C3 the 007 gate starts from 009 (scripts/gd_rehearsal.py)",
             rc == 1 and "REFUSED" in out)
        with psycopg.connect(url, autocommit=True) as c:
            step("grant model after the baseline is the 2026 picture (no browser SELECT, TRUNCATE for API roles)",
                 privileges.grant_model(c) == "2026", f"{len(exposures)} exposures recorded until 009")
            before = privileges.acl_snapshot(c)
            c.execute((ROOT / "db/proposals/009_least_privilege.proposed.sql").read_text(encoding="utf-8"))
            aud = privileges.audit(privileges.matrix(c), privileges.TARGET_009)
            exp = [e for e in privileges.exposures(privileges.matrix(c)) if e not in privileges.ACCEPTED_EXPOSURES_009]
            step("009 preview (offline): exact target matrix, no unaccepted exposure", not aud and not exp, f"{len(aud)} differences")
            c.execute((ROOT / "db/proposals/009_rollback.proposed.sql").read_text(encoding="utf-8"))
            step("009 rollback file restores the exact baseline grants", privileges.acl_snapshot(c) == before)

        # ---- failure part-way and resume (second database, same cluster) ----
        lf = ["--local-dsn", url_fail, "--evidence-dir", str(evd)]
        run_validator(["--phase", "bootstrap-marker", *lf, *g, "--execute-bootstrap"])
        files = rehearsal.migration_files()
        work = staged(files, fail_at=files[3].name)
        code, cout = cli(["db", "push", "--db-url", url_fail, "--workdir", str(work), "--yes"])
        with psycopg.connect(url_fail, autocommit=True) as c:
            hist = dbcheck.migration_history(c) or []
            digest = dbcheck.snapshot_digest(json.loads(json.dumps(dbcheck.catalogue_snapshot(c), default=str)))
            exp_steps = json.loads(rehearsal.EXPECTED_BASELINE.read_text())["steps"]
            step("a push failing in file 004 leaves exactly 001-003 applied and 004 not at all (one transaction per file)",
                 code != 0 and hist == dbcheck.versions(dbcheck.APPLIED_MIGRATIONS[:3]) and digest == exp_steps[3]["digest"],
                 f"exit {code}, history {len(hist)}")
        rc, out, ev = run_validator(["--phase", "baseline", *lf, *g])
        step("after the partial push a normal baseline run is refused", rc == 1 and "REFUSED" in out)
        rc, out, ev = run_validator(["--phase", "baseline", *lf, *g, "--resume-baseline"])
        step("resume dry run: the recorded prefix is recognised; exactly 004-006 pending", rc == 0 and "dry run only" in out)
        rc, out, ev = run_validator(["--phase", "baseline", *lf, *g, "--resume-baseline", "--execute-baseline"])
        failed = [r["check"] for r in (ev or {}).get("results", []) if not r["ok"]]
        step("resume execute: the result equals a clean baseline (all post-checks pass)", rc == 0 and not failed, f"failed: {failed}" if failed else "")

        # ---- TLS through the CLI ----
        for name, u in (("a server certificate from another CA is refused, no fallback",
                         url.replace(str(base / "ca.crt"), str(base / "other.crt"))),
                        ("a certificate for another host name is refused (127.0.0.1 is not localhost)",
                         url.replace("@localhost:", "@127.0.0.1:")),
                        ("a server without TLS is refused, no plaintext fallback",
                         url.replace(f":{tls.port}/", f":{plain.port}/"))):
            code, cout = cli(["db", "push", "--db-url", u, "--workdir", str(work), "--dry-run"])
            low = cout.lower()
            step(f"CLI: {name}", code != 0 and ("certificate" in low or "tls" in low or "ssl" in low) and pw not in cout, f"exit {code}")
        nopw = url.replace(f"postgres:{pw}@", "postgres@")
        code, cout = cli(["db", "push", "--db-url", nopw, "--workdir", str(work), "--dry-run"], {"PGPASSWORD": pw})
        step("observation: the CLI reads the password from PGPASSWORD when the URL has none", True,
             "yes" if code == 0 else f"no (exit {code})")

        # ---- refusals before any connection (hosted-shaped configurations, connections disabled) ----
        refusals_before_connecting(fp)
    finally:
        tls.stop()
        plain.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS,
               "cli": os.path.basename(os.environ["INTERNPILOT_SUPABASE_CLI"]), "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(f"## {summary['passed']} passed, {summary['failed']} failed" + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--out", help="write the summary as JSON")
    ap.add_argument("--write-expected", action="store_true", help="regenerate the recorded expectations and exit")
    a = ap.parse_args(argv)
    pg_bin = Path(a.pg_bin)
    if a.write_expected:
        return write_expected(pg_bin)
    return rehearse(pg_bin, Path(a.out) if a.out else None)


if __name__ == "__main__":
    sys.exit(main())
