#!/usr/bin/env python3
"""P4.4 offline rehearsal of the 008 gate: every 008 command of scripts/staging_validate.py, with the pinned Supabase
CLI, on a throwaway cluster built like the staging project after G-D. Local only; never touches a hosted project.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/g008_rehearsal.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>] [--locale en_US.UTF-8]
                                        [--keep-evidence <empty or new folder>]
    ... --pg-bin <dir> --write-expected     # regenerate agents/src/internpilot/data/inventory_008_2026.json and exit

The cluster is the one of scripts/gd_rehearsal.py: TLS with verify-full, the bootstrap superuser supabase_admin, a
non-superuser `postgres` that owns the database and runs every command, and the default privileges measured on
staging. Setup goes through the commands the owner ran on staging: connect, marker, baseline, 009, 007. Then:

A. entry: refusals (no fingerprint, another fingerprint, the G-D evidence missing, a change since G-D, row-level
   security off on storage.objects), then preflight-008, which changes nothing
B. migrate-008 as a read-only dry run: exactly the 008 file pending, nothing changed, bucket rows included
C. a push that fails before commit leaves nothing; then --execute-008 with every post-check; a repeat is refused;
   validate-008 gives the same result from the files; once 008 is applied the 007 commands refuse
D. behaviour: every API role can do exactly the 009 + 007 + 008 matrix, and the owner, a stranger, a visitor and the
   service role behave as reviewed with synthetic rows (rolled back)
E. revert-008: refusals, read-only dry run, then the roll-forward revert: back at the state G-D left, with a true history

What cannot be rehearsed here: on Supabase the storage tables belong to Supabase's own role, and its Storage service
enforces the bucket limits. Locally `postgres` owns the stub's storage tables. The hosted dry run reads the
capabilities; the enforcement itself needs a real upload (G-E).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gc0_rehearsal as g0
import gd_rehearsal as gd
import psycopg
import staging_validate as sv

from internpilot import dbcheck, privprobe, release
from internpilot.targets import SUPABASE_CLI

ROLES = ("public", "anon", "authenticated", "service_role")
RLS_CHECK = "row-level security is on for storage.objects (the delete policy, like 002's policies, depends on it)"
STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def state(dsn: str) -> dict[str, Any]:
    """What 'nothing changed' means here, measured by the rehearsal itself: the Gate D rehearsal's measurements plus
    the bucket rows, which no snapshot holds."""
    with psycopg.connect(dsn) as c:
        rows = dbcheck.buckets(c)
    return {**gd.state(dsn), "buckets": rows}


def journey(dsn: str) -> list[tuple[str, bool, str]]:
    """The paths 008 exists for, as the owner, a stranger, a visitor and the service role. One transaction on the
    owner connection (postgres, not a superuser), synthetic rows, always rolled back."""
    A, B = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"), uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2")
    res: list[tuple[str, bool, str]] = []
    with psycopg.connect(dsn) as c:
        def act(name: str, query: str, params: Any = None, *, refused: str | None = None) -> Any:
            c.execute("savepoint j")
            try:
                cur = c.execute(query, params)                      # once: a second run would see the first one's effect
                rows = cur.fetchall() if cur.description else None
                c.execute("release savepoint j")
                res.append((name, refused is None, "" if refused is None else "expected a refusal"))
                return rows
            except psycopg.Error as e:
                c.execute("rollback to savepoint j")
                msg = (e.diag.message_primary or str(e)).splitlines()[0]
                res.append((name, refused is not None and refused in msg, msg[:110]))
                return None

        def as_role(role: str, user: uuid.UUID | None = None) -> None:
            c.execute("reset role")
            c.execute(f"set local role {role}")
            c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user) if user else "",))
            c.execute("select set_config('request.jwt.claim.role', %s, true)", (role,))

        c.execute("insert into auth.users(id, email) values (%s, 'a@example.test'), (%s, 'b@example.test')", (A, B))
        c.execute("insert into public.app_owner(owner_id) values (%s)", (A,))
        docs: dict[str, tuple[uuid.UUID, str]] = {}
        for label, status in (("pending", "pending"), ("second", "pending"), ("uploaded", "uploaded")):
            key = f"{A}/{uuid.uuid4()}.pdf"
            row = c.execute(
                "insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, size_bytes, status, "
                "uploaded_at) values (%s, 'candidate-originals', %s, 'original_cv', 'application/pdf', 1024, %s, "
                "case when %s = 'uploaded' then now() end) returning id", (A, key, status, status)).fetchone()
            assert row is not None
            docs[label] = (row[0], key)
            c.execute("insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s)", (key, A))
        reject = "select public.reject_candidate_document(%s, %s)"
        delete = "delete from storage.objects where bucket_id = 'candidate-originals' and name = any(%s) returning name"
        keys = [k for _, k in docs.values()]

        as_role("anon")
        act("visitor: reject_candidate_document() is not executable", reject, (docs["pending"][0], "malformed"), refused="permission denied")
        gone = act("visitor: delete of the owner's objects removes nothing", delete, (keys,))
        res.append(("visitor: no object removed", gone == [], str(gone)))
        as_role("service_role")
        act("service role: reject_candidate_document() is not executable", reject, (docs["pending"][0], "malformed"), refused="permission denied")
        as_role("authenticated", B)
        act("stranger: reject_candidate_document() refused", reject, (docs["pending"][0], "malformed"), refused="NOT_OWNER")
        gone = act("stranger: delete of the owner's objects removes nothing", delete, (keys,))
        res.append(("stranger: no object removed", gone == [], str(gone)))
        as_role("authenticated", A)
        act("owner: a reason outside the fixed list is refused", reject, (docs["pending"][0], "because"), refused="VALIDATION")
        act("owner: an uploaded document cannot be rejected", reject, (docs["uploaded"][0], "malformed"), refused="NOT_FOUND_OR_NOT_PENDING")
        gone = act("owner: delete before any rejection (rows pending, pending, uploaded)", delete, ([docs["uploaded"][1]],))
        res.append(("owner: the uploaded document's object cannot be deleted", gone == [], str(gone)))
        act("owner: reject_candidate_document(pending, 'malformed')", reject, (docs["pending"][0], "malformed"))
        act("owner: a second rejection of the same document is refused", reject, (docs["pending"][0], "malformed"), refused="NOT_FOUND_OR_NOT_PENDING")
        gone = act("owner: delete of all three objects", delete, (keys,))
        res.append(("owner: exactly the rejected and the still-pending objects are removed; the uploaded one stays",
                    sorted(r[0] for r in gone or []) == sorted([docs["pending"][1], docs["second"][1]]), f"{len(gone or [])} removed"))
        c.execute("reset role")
        by_id = {r[0]: str(r[1]) for r in c.execute("select id, status from public.candidate_documents").fetchall()}
        res.append(("statuses: failed, pending, uploaded", [by_id[docs[k][0]] for k in ("pending", "second", "uploaded")]
                    == ["failed", "pending", "uploaded"], str(sorted(by_id.values()))))
        ev = c.execute("select actor, event_type, metadata->>'reason' from public.audit_events where entity_id = %s "
                       "and event_type = 'document_rejected'", (docs["pending"][0],)).fetchall()
        res.append(("one audit event with the reason", [tuple(r) for r in ev] == [("owner", "document_rejected", "malformed")], str(ev)))
        c.rollback()
    return res


def cluster(pg_bin: Path, locale: str) -> tuple[gd.Cluster, Path, str]:
    base = Path(tempfile.mkdtemp(prefix="g008-"))
    g0.make_pki(base)
    return gd.Cluster(pg_bin, base, locale), base, secrets.token_urlsafe(18)


def server_17(cl: gd.Cluster) -> str | None:
    with psycopg.connect(cl.admin(), autocommit=True) as su:
        row = su.execute("select current_setting('server_version'), current_setting('server_version_num')::int").fetchone()
    assert row is not None
    if int(row[1]) < 170000:
        print(f"this server is PostgreSQL {row[0]}; the 008 rehearsal needs PostgreSQL 17, as staging runs")
        return None
    return str(row[0])


def write_expected(pg_bin: Path) -> int:
    """Record what 008 adds to the schema inventory (dbcheck.EXPECTED_008): on the staging-like cluster after 001-006,
    009 and 007 through the CLI, apply 008 as postgres and keep the rows that are new."""
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    cl, base, pw = cluster(pg_bin, "en_US.UTF-8")
    try:
        version = server_17(cl)
        if version is None:
            return 2
        gd.staging_like(cl, sv.measured_2026(), pw)
        sv.SECRETS.append(pw)
        seq = release.prefix("007")
        for n in (6, 7, 8):
            code, out, _ = gd.push_through_cli(cl.url(pw), seq[:n])
            if code != 0:
                print(out[-800:])
                return 1
        with psycopg.connect(cl.owner()) as c:
            s1 = sv._as_lists(dbcheck.catalogue_snapshot(c))
            c.execute(dbcheck.PROPOSAL_008.read_text(encoding="utf-8"))
            rest, own = dbcheck.split_008(sv._as_lists(dbcheck.catalogue_snapshot(c)))
            c.rollback()
        if rest != s1 or sorted(own) != ["function_grants", "functions", "policies"]:
            print("008 changed something else in the inventory, or not what was expected:", sorted(own))
            return 1
        dbcheck.EXPECTED_008.write_text(json.dumps(own, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {dbcheck.EXPECTED_008.relative_to(ROOT)} (PostgreSQL {version}): " + ", ".join(f"{k} {len(v)}" for k, v in sorted(own.items())))
        return 0
    finally:
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)


def rehearse(pg_bin: Path, locale: str, out_file: Path | None, keep: Path | None = None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    cl, base, pw = cluster(pg_bin, locale)
    evd, hidden = base / "evidence", base / "hidden"
    hidden.mkdir()
    run = g0.run_validator
    try:
        version = server_17(cl)
        if version is None:
            return 2
        EVIDENCE.update(server=version, locale=locale, cli=SUPABASE_CLI)
        print(f"## 008 gate rehearsal — PostgreSQL {version}, {locale}", flush=True)
        gd.staging_like(cl, sv.measured_2026(), pw)
        url, owner = cl.url(pw), cl.owner()
        local = ["--local-dsn", url, "--evidence-dir", str(evd)]

        # ---- setup: the commands of G-B to G-D, as on staging ----
        rc, out, ev = run(["--phase", "connect", *local])
        fp = (ev or {}).get("server_fingerprint_sha256") or ""
        g = ["--expect-server-fingerprint", fp]
        done = []
        for phase, flag in (("bootstrap-marker", "--execute-bootstrap"), ("baseline", "--execute-baseline"),
                            ("privileges-009", "--execute-009"), ("migrate-007", "--execute-007")):
            r, _, e = run(["--phase", phase, *local, *g, flag])
            done.append((phase, r, gd.counts(e)))
        step("setup as on staging: connect, marker, baseline 001-006, 009 and 007, each through its real command over "
             "verify-full with the pinned CLI", rc == 0 and all(r == 0 for _, r, _ in done),
             "; ".join(f"{p} {r} ({c})" for p, r, c in done))
        s_007 = state(owner)
        pinned = release.statement_digests()
        step("the state G-D left: history 001-006, 009, 007 with the pinned statement digests; only the 51 reference rows; the "
             "three buckets without limits", [(v, d) for v, _, d in s_007["history"]] == [(e.version, pinned.get(str(e.version)))
                                                                                         for e in release.prefix("007")]
             and {t: n for t, n in s_007["rows"].items() if n} == {"pipeline_transitions": dbcheck.transition_count()}
             and s_007["buckets"] == dbcheck.BUCKETS_BEFORE_008, s_007["inventory"][:16] + "…")
        EVIDENCE["S1_digest"] = s_007["inventory"]

        # ---- A. entry state and refusals ----
        rc, out, _ = run(["--phase", "preflight-008", *local])
        step("preflight-008 without --expect-server-fingerprint is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, ev = run(["--phase", "preflight-008", *local, "--expect-server-fingerprint", "1" * 64])
        step("preflight-008 with another server's fingerprint is refused", rc == 1 and "REFUSED" in out
             and "server fingerprint equals --expect-server-fingerprint" in gd.failed(ev))
        for f in evd.glob("migrate-007_*.json"):
            f.rename(hidden / f.name)
        rc, out, ev = run(["--phase", "preflight-008", *local, *g])
        for f in list(hidden.iterdir()):
            f.rename(evd / f.name)
        step("preflight-008 without the G-D execute evidence is refused; it never records the current state instead",
             rc == 1 and "REFUSED" in out and not (evd / sv.G008_PLAN).exists()
             and any("G-D execute evidence is in the evidence folder" in n for n in gd.failed(ev)), gd.counts(ev)[:160])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("create table public.g008_drift (i int)")
        rc, out, ev = run(["--phase", "preflight-008", *local, *g])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("drop table public.g008_drift")
        step("preflight-008 after a change since G-D (one extra table) is refused; nothing was put on file",
             rc == 1 and "REFUSED" in out and not (evd / sv.G008_PLAN).exists()
             and any("nothing changed since G-D" in n for n in gd.failed(ev)) and state(owner) == s_007, gd.counts(ev)[:160])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter table storage.objects disable row level security")
        rc, out, ev = run(["--phase", "preflight-008", *local, *g])
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter table storage.objects enable row level security")
        step("preflight-008 is refused when row-level security is off on storage.objects, which no snapshot would show",
             rc == 1 and "REFUSED" in out and gd.failed(ev) == [RLS_CHECK], gd.counts(ev)[:200])
        rc, out, ev = run(["--phase", "preflight-008", *local, *g])
        files = [sv.G008_BEFORE_SNAPSHOT, sv.S1_FILE, sv.R0B_FILE, sv.G008_PLAN]
        step("preflight-008 passes on the state G-D left: read-only session, capabilities present, the snapshot, S1, the record "
             "fingerprints and the plan are on file; nothing changed", rc == 0 and "this session is read-only" in out
             and all((evd / f).exists() for f in files) and state(owner) == s_007, gd.counts(ev))

        # ---- B. read-only dry run ----
        name = release.entry("008").filename
        rc, out, ev = run(["--phase", "migrate-008", *local, *g])
        e = ev or {}
        step(f"migrate-008 dry run: every check passes and the CLI lists exactly {name}", rc == 0 and "read-only dry run only" in out
             and f"CLI dry run lists exactly one pending migration: {name}" in out, gd.counts(ev))
        step("the dry run's session was read-only and nothing changed: history, inventory, exact grants, default privileges, "
             "everything outside public, row counts and bucket rows are identical before and after",
             "dry run: this session is read-only" in out and state(owner) == s_007)
        step("the dry run states what 008 will add without executing it", e.get("plan_summary") == {
            "functions": 1, "policies_on_storage_objects": 1, "grants": 1, "buckets_with_limits": 3, "inventory_rows": 5}, str(e.get("plan_summary")))

        # ---- C. a failing push, then the real one ----
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres set lock_timeout = '3s'")
        with psycopg.connect(cl.admin()) as blocker:              # a reader on storage.objects: CREATE POLICY has to wait for it
            blocker.execute("lock table storage.objects in access share mode")
            rc, out, ev = run(["--phase", "migrate-008", *local, *g, "--execute-008"])
            blocker.rollback()
        with psycopg.connect(cl.admin(), autocommit=True) as su:
            su.execute("alter role postgres reset lock_timeout")
        step("a push that fails before commit leaves nothing: the server cancels 008 at its policy (lock timeout), the validator "
             "confirms history still ends at 007, no 008 object, buckets without limits, grants unchanged, and stops",
             rc == 1 and "STOP: preserve this evidence" in out and any(n.startswith("supabase db push --yes exit 0") for n in gd.failed(ev))
             and not any(n.startswith("nothing was committed") for n in gd.failed(ev)) and state(owner) == s_007, gd.counts(ev)[:200])
        rc, out, ev = run(["--phase", "migrate-008", *local, *g, "--execute-008"])
        s_008 = state(owner)
        step("migrate-008 --execute-008: pushed through the CLI in one transaction; every post-check passes (history and digests, "
             "008's objects as rehearsed, exact grants, S2 minus 008 = S1, whole database, outside public, buckets, records, "
             "authorization as each role)", rc == 0 and "post-checks (after commit)" in out, gd.counts(ev))
        v008, d008 = str(release.entry("008").version), pinned.get(str(release.entry("008").version))
        step("history records 008 under its approved version, and the statements the CLI stored equal the pinned digest",
             s_008["history"][-1] == (v008, "008_upload_verification", d008) and s_008["history"][:-1] == s_007["history"],
             f"{v008} {str(d008)[:16]}…")
        new = sorted(set(s_008["acl"]) - set(s_007["acl"]))
        step("independently: one grant added (EXECUTE on the function for authenticated) and none removed; default privileges "
             "and row counts unchanged; the three bucket rows carry the limits",
             set(s_007["acl"]) <= set(s_008["acl"]) and len(new) == 1 and new[0][0] == "function" and new[0][2:] == ("authenticated", "EXECUTE", False)
             and s_008["default_acl"] == s_007["default_acl"] and s_008["rows"] == s_007["rows"]
             and s_008["buckets"] == dbcheck.BUCKETS_AFTER_008, str(new)[:120])
        rc, out, ev = run(["--phase", "migrate-008", *local, *g, "--execute-008"])
        step("running migrate-008 again is refused (the database is no longer the state G-D left); nothing changed",
             rc == 1 and "REFUSED" in out and state(owner) == s_008)
        rc, out, ev = run(["--phase", "validate-008", *local, *g])
        step("validate-008 (read-only) repeats every post-check from the files written before the push",
             rc == 0 and "this session is read-only" in out and state(owner) == s_008, gd.counts(ev))
        moved = evd / sv.G008_BEFORE_OUTSIDE
        moved.rename(hidden / moved.name)
        rc, out, ev = run(["--phase", "validate-008", *local, *g])
        (hidden / moved.name).rename(moved)
        step("validate-008 fails visibly when a file from before the push is missing", rc == 1
             and any("outside public" in n for n in gd.failed(ev)), gd.counts(ev)[:160])
        rc, out, ev = run(["--phase", "validate-007", *local, *g])
        rc2, out2, _ = run(["--phase", "revert-007", *local, *g, "--revert-version", str(int(v008) + 20000)])
        step("once 008 is applied the 007 commands refuse: validate-007 fails and revert-007 is refused, so an undo goes in "
             "order, 008 first", rc == 1 and rc2 == 1 and "REFUSED" in out2 and state(owner) == s_008)

        # ---- D. behaviour ----
        with psycopg.connect(owner) as c:
            diffs, can = {}, {}
            for role in ROLES:
                observed = privprobe.probe(c, role)
                c.rollback()
                d = privprobe.compare(observed, privprobe.target_008(role, c)) + privprobe.compare(observed, privprobe.declared(c, role))
                c.rollback()
                if d or observed["lock_access_exclusive"] or any(observed["sequences"].values()):
                    diffs[role] = d[:3] or ["lock or sequence right"]
                can[role] = dbcheck.FUNCTION_008 in observed["functions"]
        step("after 008 every role can do exactly the 009 + 007 + 008 matrix (statement by statement, as a non-superuser owner); "
             "only authenticated can call the new function", not diffs and can == {"public": False, "anon": False, "authenticated": True,
                                                                                 "service_role": False}, str(diffs or can)[:240])
        j = journey(owner)
        EVIDENCE["journey"] = j
        bad = [f"{n}: {d}" for n, ok_, d in j if not ok_]
        step(f"behaviour with synthetic rows, rolled back ({len(j)} checks): the owner rejects and removes; a stranger, a visitor "
             "and the service role cannot; an uploaded document is never touched", not bad, "; ".join(bad[:3]))
        step("the behaviour transaction left nothing behind", state(owner) == s_008)

        # ---- E. roll-forward revert ----
        early, late = "20261122000000", str(int(v008) + 10000)
        rc, out, ev = run(["--phase", "revert-008", *local, *g])
        step("revert-008 without --revert-version is refused before connecting", rc == 2 and "REFUSED" in out)
        rc, out, ev = run(["--phase", "revert-008", *local, *g, "--revert-version", early])
        step("revert-008 with a version earlier than an applied migration is refused", rc == 1 and state(owner) == s_008)
        rc, out, ev = run(["--phase", "revert-008", *local, *g, "--revert-version", late])
        step("revert-008 dry run: read-only, exactly the revert file pending, nothing changed",
             rc == 0 and "read-only dry run only" in out and state(owner) == s_008, gd.counts(ev))
        rc, out, ev = run(["--phase", "revert-008", *local, *g, "--revert-version", late, "--execute-revert-008"])
        s_rev = state(owner)
        step("revert-008 --execute-revert-008: the compensating script pushed as a new migration; every post-check passes",
             rc == 0 and "post-checks (after commit)" in out, gd.counts(ev))
        step("after the revert: inventory, exact grants, default privileges, everything outside public, the whole-database "
             "snapshot, row counts and bucket rows equal the state G-D left; history keeps 008 and records its revert",
             all(s_rev[k] == s_007[k] for k in ("whole", "inventory", "acl", "default_acl", "outside", "rows", "buckets"))
             and [(v, n) for v, n, _ in s_rev["history"]] == [(v, n) for v, n, _ in s_008["history"]] + [(late, "008_rollback")])
        rc, out, ev = run(["--phase", "preflight-008", *local, *g])
        step("after a revert the gate does not simply start again: preflight-008 is refused (the history shows 008 and its "
             "revert), so the next step is the owner's decision", rc == 1 and "REFUSED" in out)
    finally:
        if keep is not None and evd.exists():
            shutil.copytree(evd, keep, dirs_exist_ok=True)
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS, "evidence": EVIDENCE,
               "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## 008 gate rehearsal: {summary['passed']} passed, {summary['failed']} failed" + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--locale", default="en_US.UTF-8", help="cluster locale (staging sorts text like en_US.UTF-8)")
    ap.add_argument("--out", help="write the summary as JSON")
    ap.add_argument("--keep-evidence", help="copy the validator's evidence folder of this throwaway database here")
    ap.add_argument("--write-expected", action="store_true", help="regenerate the recorded 008 inventory rows and exit")
    a = ap.parse_args(argv)
    if a.write_expected:
        return write_expected(Path(a.pg_bin))
    keep = Path(a.keep_evidence) if a.keep_evidence else None
    if keep is not None and keep.exists() and any(keep.iterdir()):
        print("--keep-evidence needs an empty or new folder")
        return 2
    return rehearse(Path(a.pg_bin), a.locale, Path(a.out) if a.out else None, keep)


if __name__ == "__main__":
    sys.exit(main())
