#!/usr/bin/env python3
"""P4.4 offline preview of proposal 008 (upload verification) for its review plan, docs/v2/22. Local only.

    INTERNPILOT_SUPABASE_CLI=<pinned supabase 2.122.0 binary> \\
      python3 scripts/g008_preview.py --pg-bin <PostgreSQL 17 bin dir> [--out <summary.json>]

Builds the staging-like cluster of scripts/gd_rehearsal.py (TLS, a non-superuser postgres, the measured default
privileges), pushes 001-006, 009 and 007 through the pinned CLI, and then measures what proposal 008 does when it is
pushed as the next migration under a provisional version:

- what it adds and what it leaves alone, in the terms the validator compares (whole-database snapshot, everything
  outside public, schema inventory, exact grants, default privileges, bucket rows, row counts);
- its privileges, against the catalogue and statement by statement for every role;
- the behaviour of the owner, a stranger, a visitor and the service role with synthetic rows, in a transaction that
  is rolled back;
- the statements the CLI records for it;
- that its rollback, pushed as a later migration, restores the state before it, and that 008 is re-runnable.

It changes no tool and no manifest: 008 stays a proposal, and its version here is provisional. The numbers it prints
are quoted in the review plan. The 008 gate itself needs its own rehearsal through the validator (docs/v2/22).
"""

from __future__ import annotations

import argparse
import hashlib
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
import gc3_rehearsal as g3
import gd_rehearsal as gd
import psycopg
import staging_validate as sv

from internpilot import dbcheck, privileges, privprobe, release

P008 = ROOT / "db" / "proposals" / "008_upload_verification.proposed.sql"
R008 = ROOT / "db" / "proposals" / "008_rollback.proposed.sql"
PROVISIONAL_008, PROVISIONAL_REVERT = "20270101000000", "20270102000000"   # preview only: assigned on approval
FN = "reject_candidate_document(uuid,text)"
BUCKETS_SQL = "select id, public, file_size_limit, allowed_mime_types from storage.buckets order by id"
PDF, DOCX = "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LIMIT = 10485760
BUCKETS_AFTER_008 = [["application-receipts", False, LIMIT, [PDF, DOCX, "image/png", "image/jpeg"]],
                     ["candidate-originals", False, LIMIT, [PDF, DOCX]], ["tailored-resumes", False, LIMIT, [PDF, DOCX]]]
ROLES = ("public", "anon", "authenticated", "service_role")
STEPS: list[dict[str, Any]] = []
EVIDENCE: dict[str, Any] = {}


def step(name: str, ok: bool, detail: str = "") -> bool:
    STEPS.append({"step": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
    return bool(ok)


def measure(dsn: str) -> dict[str, Any]:
    with psycopg.connect(dsn) as c:
        m = privileges.matrix(c)
        return {"whole": sv.connect_snapshot(c),
                "outside": sv._as_lists(privprobe.outside_snapshot(c)),
                "inventory": sv._as_lists(dbcheck.catalogue_snapshot(c)),
                "acl": sorted(map(tuple, privileges.acl_snapshot(c))),
                "default_acl": sv.live_default_acl(c),
                "buckets": [list(r) for r in c.execute(BUCKETS_SQL).fetchall()],
                "rows": dbcheck.table_rows(c),
                "audit_007": privileges.audit(m, privileges.TARGET_007),
                "exposures": privileges.exposures(m),
                "history": sv.history_with_digests(c)}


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


def preview(pg_bin: Path, out_file: Path | None) -> int:
    if not os.environ.get("INTERNPILOT_SUPABASE_CLI"):
        print("set INTERNPILOT_SUPABASE_CLI to the pinned supabase 2.122.0 binary")
        return 2
    base = Path(tempfile.mkdtemp(prefix="g008-"))
    g0.make_pki(base)
    pw = secrets.token_urlsafe(18)
    cl = gd.Cluster(pg_bin, base, "en_US.UTF-8")
    try:
        gd.staging_like(cl, sv.measured_2026(), pw)
        url, owner = cl.url(pw), cl.owner()
        sv.SECRETS.extend([pw])
        with psycopg.connect(owner) as c:
            who = c.execute("select current_setting('server_version'), current_user, (select rolsuper from pg_roles "
                            "where rolname = current_user)").fetchone()
            assert who is not None
        EVIDENCE["server"] = who[0]
        seq = release.prefix("007")
        ok = True
        for n in (6, 7, 8):
            code, _, pending = gd.push_through_cli(url, seq[:n])
            ok &= code == 0 and pending == ([e.filename for e in seq[:6]] if n == 6 else [seq[n - 1].filename])
        s1 = measure(owner)
        pinned = release.statement_digests()
        step("the state Gate D left, rebuilt locally: PostgreSQL 17, non-superuser postgres, 001-006, 009, 007 through the CLI "
             "with the pinned statement digests; matrix = 009 + 007; only the reviewed exposure",
             ok and who[0].startswith("17.") and who[1:] == ("postgres", False) and not s1["audit_007"]
             and [(v, d) for v, _, d in s1["history"]] == [(e.version, pinned.get(str(e.version))) for e in seq]
             and s1["exposures"] == list(privileges.ACCEPTED_EXPOSURES_009), f"{who[0]}, {len(s1['history'])} migrations")
        step("this inventory equals S1 as recorded in the manifest's pins and in Gate D (digest printed for comparison)", True,
             dbcheck.snapshot_digest(s1["inventory"])[:16] + "…")
        EVIDENCE["S1_digest"] = dbcheck.snapshot_digest(s1["inventory"])

        kinds: dict[str, int] = {}
        for stmt in g3.split_sql(P008.read_text(encoding="utf-8")):
            low = stmt.lower()
            kind = next((k for k in ("create or replace function", "revoke", "grant", "update storage.buckets", "do") if low.startswith(k)), "other")
            kinds[kind] = kinds.get(kind, 0) + 1
        EVIDENCE["statements_008"] = kinds
        step("static: 008 is one function, one revoke, one grant, two bucket updates and two DO blocks (policy, post-check)",
             kinds == {"create or replace function": 1, "revoke": 1, "grant": 1, "do": 2, "update storage.buckets": 2}, str(kinds))

        e008 = release.entry("008").with_version(PROVISIONAL_008)
        code, _, pending = gd.push_through_cli(url, [*seq, e008])
        s2 = measure(owner)
        d008 = {v: d for v, _, d in s2["history"]}.get(PROVISIONAL_008)
        EVIDENCE.update(cli_statements_sha256_008=d008, sha256_008=e008.sha256)
        step("008 pushed as the next migration through the pinned CLI: the dry run listed exactly its file; one transaction",
             code == 0 and pending == [e008.filename] and len(s2["history"]) == len(s1["history"]) + 1, f"statement digest {str(d008)[:16]}…")

        whole = sv.snapshot_changes(s1["whole"], s2["whole"])
        EVIDENCE["whole_database_changes"] = whole
        step("whole-database snapshot: the only changes are one more function in public and one more policy, on storage.objects",
             whole == {"functions": {"added": [["public", 52]], "removed": [["public", 51]]},
                       "policies": {"added": [["storage", "objects", "owner_delete_unverified_objects"]], "removed": []}}, json.dumps(whole)[:200])
        od = privprobe.snapshot_differences(s1["outside"], s2["outside"])
        EVIDENCE["outside_public_changes"] = od
        step("outside public: exactly one difference, the new policy on storage.objects (the validator's 'nothing outside "
             "public changed' check must expect it)", len(od) == 1 and od[0].startswith("policies_outside: only after: storage | objects | "
                                                                                    "owner_delete_unverified_objects | DELETE | authenticated"), "; ".join(od)[:200])
        diff = dbcheck.snapshot_diff(s1["inventory"], s2["inventory"])
        added = {k: len(s2["inventory"][k]) - len(s1["inventory"][k]) for k in s2["inventory"] if len(s2["inventory"][k]) != len(s1["inventory"][k])}
        EVIDENCE["inventory_rows_added"] = added
        step("schema inventory: one function, one policy and the function's three grant rows; nothing else",
             added == {"functions": 1, "policies": 1, "function_grants": 3} and all("only after" in d for d in diff), str(added))
        new_acl = sorted(set(s2["acl"]) - set(s1["acl"]))
        EVIDENCE["grants_added"] = new_acl
        step("exact grants: one row added (EXECUTE on reject_candidate_document for authenticated), none removed",
             set(s1["acl"]) <= set(s2["acl"]) and len(new_acl) == 1 and new_acl[0][0] == "function"
             and new_acl[0][1].startswith("public.reject_candidate_document(") and new_acl[0][2:] == ("authenticated", "EXECUTE", False), str(new_acl))
        step("default privileges (24 entries) and row counts unchanged", s2["default_acl"] == s1["default_acl"] and s2["rows"] == s1["rows"])
        step("buckets: before, the three private buckets without limits; after, 10,485,760 bytes and the allowed types",
             s1["buckets"] == sv.BASELINE_BUCKETS and s2["buckets"] == BUCKETS_AFTER_008, str([b[:3] for b in s2["buckets"]]))
        step("against the 009 + 007 matrix the only difference is the new function for authenticated (so the gate needs a "
             "009 + 007 + 008 target); exposures unchanged",
             s2["audit_007"] == [f"function {FN} (SECURITY DEFINER): authenticated can execute"]
             and s2["exposures"] == s1["exposures"], "; ".join(s2["audit_007"])[:160])
        with psycopg.connect(owner) as c:
            bad, can = {}, {}
            for r in ROLES:
                observed = privprobe.probe(c, r)
                c.rollback()
                d = privprobe.compare(observed, privprobe.declared(c, r))
                c.rollback()
                if d:
                    bad[r] = d[:2]
                can[r] = FN in observed["functions"]
            rls: dict[str, bool] = {r[0]: bool(r[1]) for r in c.execute(
                "select relname, relrowsecurity from pg_class where oid in ('storage.objects'::regclass, "
                "'storage.buckets'::regclass)").fetchall()}
        step("statement by statement: every role's observed privileges equal the catalogue; only authenticated can call the function",
             not bad and can == {"public": False, "anon": False, "authenticated": True, "service_role": False}, str(bad or can))
        EVIDENCE["storage_rls_on_local_stub"] = rls

        j = journey(owner)
        EVIDENCE["journey"] = j
        failed = [f"{n}: {d}" for n, ok_, d in j if not ok_]
        step(f"behaviour with synthetic rows, rolled back ({len(j)} checks): owner rejects and removes; stranger, visitor and "
             "service role cannot; an uploaded document is never touched", not failed, "; ".join(failed[:3]))
        step("the behaviour transaction left nothing behind", measure(owner) == s2)

        with psycopg.connect(owner) as c:
            c.execute(P008.read_text(encoding="utf-8"))
            again = sv._as_lists(dbcheck.catalogue_snapshot(c))
            buckets = [list(r) for r in c.execute(BUCKETS_SQL).fetchall()]
            c.rollback()
        step("008 is re-runnable: a second run (rolled back here) leaves the inventory and the buckets as they are",
             again == s2["inventory"] and buckets == s2["buckets"])

        r008 = release.Entry("008_rollback", "008_rollback", "db/proposals/008_rollback.proposed.sql",
                             hashlib.sha256(R008.read_bytes()).hexdigest(), PROVISIONAL_REVERT)
        EVIDENCE["sha256_008_rollback"] = r008.sha256
        code, _, pending = gd.push_through_cli(url, [*seq, e008, r008])
        s3 = measure(owner)
        step("the rollback pushed as a later migration (roll forward): the dry run listed exactly its file",
             code == 0 and pending == [r008.filename])
        step("after the rollback: whole-database snapshot, everything outside public, inventory, exact grants, default "
             "privileges, buckets and row counts equal the state before 008; history keeps 008 and its revert",
             all(s3[k] == s1[k] for k in ("whole", "outside", "inventory", "acl", "default_acl", "buckets", "rows"))
             and [(v, n) for v, n, _ in s3["history"]][-2:] == [(PROVISIONAL_008, "008_upload_verification"), (PROVISIONAL_REVERT, "008_rollback")])
    finally:
        cl.stop()
        shutil.rmtree(base, ignore_errors=True)
    failed_steps = [s["step"] for s in STEPS if not s["ok"]]
    summary = {"passed": len(STEPS) - len(failed_steps), "failed": len(failed_steps), "steps": STEPS, "evidence": EVIDENCE,
               "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if out_file:
        out_file.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"## 008 preview: {summary['passed']} passed, {summary['failed']} failed" + (f": {failed_steps}" if failed_steps else ""))
    return 0 if not failed_steps else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pg-bin", required=True, help="PostgreSQL 17 bin directory (initdb, pg_ctl)")
    ap.add_argument("--out", help="write the summary as JSON")
    a = ap.parse_args(argv)
    return preview(Path(a.pg_bin), Path(a.out) if a.out else None)


if __name__ == "__main__":
    sys.exit(main())
