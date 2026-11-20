#!/usr/bin/env python3
"""Hosted validation against the owner's DISPOSABLE STAGING Supabase project only (docs/PHASE_ACCEPTANCE.md P1-03,
T21, T22, P1-10; P4.4 G-E).

    agents/.venv/bin/python scripts/hosted_check.py --staging-env private/internpilot2/staging/staging.env --expect-ref <ref>

P4.4 G-A: this script writes (test users, a temporary app owner, an uploaded object, audit cleanup), so it runs only
against the owner-approved staging target (internpilot.targets): explicit staging env file with STAGING_* names, not on
the production denylist, approval unchanged, staging marker present on the database. It never reads agents/.env or
apps/web/.env.local, and refuses the live project. Prints PASS/FAIL per check; never prints secret values.

What it does (and undoes):
  1. Inspects migrations, extensions, buckets and policies over the database connection.
  2. Creates two throwaway auth users (random example.test emails, random passwords) through the admin API.
  3. Temporarily registers user A as the app owner (restores the previous owner row afterwards).
  4. Exercises RLS and owner functions through PostgREST as A, as B and anonymously (T21).
  5. Uploads a tiny PDF as A through a signed upload URL, checks signed-URL expiry and public-URL denial (T22),
     and that B cannot read or write A's objects.
  6. Deletes the object, the test rows and the two users (audit rows are purged through a controlled trigger bypass).
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))
from internpilot.targets import (
    TargetRefused,
    assert_connected_as,
    checked_repo_root,
    resolve_staging,
    scrub,
    verify_staging_connection,
)

RESULTS: list[tuple[str, bool, str]] = []
SECRETS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    detail = scrub(detail, SECRETS)
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{(' — ' + detail) if detail else ''}")


class Api:
    def __init__(self, url: str, apikey: str):
        self.url = url.rstrip("/")
        self.apikey = apikey

    def call(self, method: str, path: str, body: bytes | dict | None = None, token: str | None = None, headers: dict | None = None):
        h = {"apikey": self.apikey, **(headers or {})}
        if token:
            h["Authorization"] = f"Bearer {token}"
        data = None
        if isinstance(body, dict):
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        elif isinstance(body, bytes):
            data = body
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw and r.headers.get_content_type() == "application/json" else raw)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="hosted checks on the approved disposable staging project")
    ap.add_argument("--staging-env", help="explicit staging env file (no environment-variable default)")
    ap.add_argument("--expect-ref", help="the approved staging project ref, typed for this command")
    ap.add_argument("--repo-root", help="the checkout whose private/ folder holds the staging files")
    a = ap.parse_args(argv)
    try:
        root = checked_repo_root(a.repo_root) if a.repo_root else ROOT
        target = resolve_staging(a.staging_env, root, expect_ref=a.expect_ref, need_api=True)
    except TargetRefused as e:
        print(f"REFUSED: {e}")
        return 2
    SECRETS.extend(target.secrets())
    url, pub, secret, dsn = target.api_url, target.publishable_key, target.secret_key, target.dsn
    assert url and secret and dsn
    print(f"      target: {target.label()}")
    gateway_fallback = not pub
    if gateway_fallback:
        print("      note: NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY is empty; using the secret key only as the gateway apikey. "
              "Roles still come from each user's JWT; the anonymous-access check is SKIPPED.")
    anon = Api(url, pub or secret)
    admin = Api(url, secret)
    owner_env = target.owner_user_id
    tag = secrets.token_hex(4)
    users: dict[str, dict[str, str]] = {}
    created_ids: list[str] = []
    prev_owner: str | None = None
    object_key: str | None = None
    conn = psycopg.connect(dsn, autocommit=True, connect_timeout=15)
    try:
        assert_connected_as(conn, target)                           # the open connection is the approved endpoint
        verify_staging_connection(conn, target, expect="marked")   # before any write: the database proves it is staging
    except TargetRefused as e:
        conn.close()
        print(f"REFUSED: {e}")
        return 2

    try:
        # ---- 1. database-level inspection ----
        tables = {r[0] for r in conn.execute("select tablename from pg_tables where schemaname='public'").fetchall()}
        check("migration tables present", {"candidate_profiles", "work_items", "app_owner", "candidate_documents"} <= tables, f"{len(tables)} public tables")
        mig = conn.execute("select to_regclass('supabase_migrations.schema_migrations')").fetchone()[0]
        if mig:
            versions = [r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations order by 1").fetchall()]
            check("supabase CLI migration history", len(versions) >= 2, f"versions={versions}")
        else:
            check("supabase CLI migration history", False, "no supabase_migrations.schema_migrations table (applied with psql instead?)")
        rls = conn.execute("select count(*) from pg_class where relnamespace='public'::regnamespace and relkind='r' and not relrowsecurity").fetchone()[0]
        check("RLS enabled on every public table", rls == 0, f"{rls} without RLS")
        ext = {r[0]: r[1] for r in conn.execute("select name, installed_version from pg_available_extensions where name in ('pg_cron','supabase_vault','pgsodium','pgcrypto')").fetchall()}
        check("P1-10 pg_cron available", "pg_cron" in ext, f"installed={ext.get('pg_cron')}")
        check("P1-10 supabase_vault available", "supabase_vault" in ext, f"installed={ext.get('supabase_vault')}")
        buckets = {r[0]: r[1] for r in conn.execute("select id, public from storage.buckets").fetchall()}
        check("three private buckets", {"candidate-originals", "tailored-resumes", "application-receipts"} <= set(buckets) and not any(buckets.values()), str(buckets))
        pol = {r[0] for r in conn.execute("select cmd from pg_policies where schemaname='storage' and tablename='objects' and policyname like 'owner_%'").fetchall()}
        check("storage policies select+insert only", pol == {"SELECT", "INSERT"}, str(pol))
        try:
            conn.execute("update public.audit_events set event_type = event_type where false")
            conn.execute("insert into public.audit_events(owner_id, actor, event_type, entity_type) values (gen_random_uuid(), 'system','probe','probe')")
            check("audit immutable (hosted)", False, "insert with random owner should have failed FK")
        except psycopg.Error as e:
            check("audit FK/immutability wiring", "foreign key" in str(e) or "IMMUTABLE" in str(e), str(e).splitlines()[0][:90])

        # ---- 2. test identities ----
        for name in ("A", "B"):
            email = f"p1-rls-{name.lower()}-{tag}@example.test"
            pw = secrets.token_urlsafe(24)
            st, body = admin.call("POST", "/auth/v1/admin/users", {"email": email, "password": pw, "email_confirm": True}, token=secret)
            if st not in (200, 201):
                check(f"create test user {name}", False, f"HTTP {st} {str(body)[:120]}")
                return 1
            users[name] = {"id": body["id"], "email": email, "pw": pw}
            created_ids.append(body["id"])
        check("two throwaway test users created", True, "emails under example.test; passwords not shown")

        # ---- 3. temporary owner registration ----
        row = conn.execute("select owner_id::text from public.app_owner").fetchone()
        prev_owner = row[0] if row else None
        if prev_owner and prev_owner != users["A"]["id"]:
            print(f"      note: app_owner currently holds {prev_owner[:8]}…; temporarily replacing with test user A, will restore")
            conn.execute("delete from public.app_owner")
        if prev_owner != users["A"]["id"]:
            conn.execute("insert into public.app_owner(owner_id) values (%s)", (users["A"]["id"],))

        # ---- 4. sign in and RLS (T21) ----
        tok: dict[str, str] = {}
        for name, u in users.items():
            st, body = anon.call("POST", "/auth/v1/token?grant_type=password", {"email": u["email"], "password": u["pw"]})
            if st != 200:
                check(f"sign in {name}", False, f"HTTP {st} {str(body)[:120]}")
                return 1
            tok[name] = body["access_token"]
        A, B = tok["A"], tok["B"]
        rest = lambda m, p, b=None, t=None, h=None: anon.call(m, "/rest/v1" + p, b, t, h)
        st, pid = rest("POST", "/rpc/create_profile_version", {"p_career_brief": {"tracks": ["AI Product"], "fixture": True}}, A)
        check("A creates profile via function", st == 200 and isinstance(pid, str), f"HTTP {st}")
        st, fact = rest("POST", "/evidence_facts", {"owner_id": users["A"]["id"], "profile_id": pid, "category": "skill", "claim": "Synthetic test fact", "source_ref": "cv:test"}, A, {"Prefer": "return=representation"})
        fid = fact[0]["id"] if st == 201 and isinstance(fact, list) and fact else None
        check("A inserts an unverified fact under RLS", fid is not None, f"HTTP {st}")
        st, _ = rest("POST", "/rpc/verify_fact", {"p_fact_id": fid, "p_verified": True}, A)
        check("A verifies fact via function", st in (200, 204), f"HTTP {st}")
        st, body = rest("PATCH", f"/evidence_facts?id=eq.{fid}", {"claim": "tampered"}, A, {"Prefer": "return=representation"})
        check("A cannot edit a verified fact directly", st in (200, 204) and body in ([], b""), f"HTTP {st} rows={body if isinstance(body, list) else '?'}")
        st, body = rest("PATCH", f"/candidate_profiles?id=eq.{pid}", {"work_auth_status": "owner_confirmed"}, A)
        check("A cannot set work_auth_status by direct UPDATE", st in (401, 403, 404), f"HTTP {st}")
        st, body = rest("POST", "/rpc/set_profile_eligibility", {"p_work_auth_status": "owner_confirmed", "p_school_eligibility_status": "unknown", "p_availability_start": None, "p_availability_end": None, "p_attestation": False, "p_attestation_text": None}, A)
        check("eligibility without attestation refused", st >= 400 and "ATTESTATION_REQUIRED" in str(body), f"HTTP {st}")
        for path in ("/candidate_profiles", "/evidence_facts", "/audit_events", "/app_owner", "/candidate_documents", "/work_items", "/agent_runs"):
            st, body = rest("GET", path + "?select=owner_id", None, B)
            check(f"T21 B sees nothing in {path}", st == 200 and body == [], f"HTTP {st} rows={len(body) if isinstance(body, list) else '?'}")
        if gateway_fallback:
            print("[SKIP] T21 anonymous sees nothing — needs the publishable key (web env file is empty)")
        else:
            st, body = rest("GET", "/candidate_profiles?select=id")
            check("T21 anonymous sees nothing", st in (200, 401) and (body == [] or st == 401), f"HTTP {st}")
        if owner_env:
            exists = conn.execute("select exists(select 1 from auth.users where id::text = %s)", (owner_env,)).fetchone()[0]
            check("OWNER_USER_ID matches an auth user", bool(exists), owner_env[:8] + "…")
        else:
            print("[SKIP] OWNER_USER_ID check — STAGING_OWNER_USER_ID is empty in the staging env file")
        st, body = rest("POST", "/candidate_profiles", {"owner_id": users["A"]["id"], "profile_version": 99}, B)
        check("T21 B cannot insert a profile for A", st in (401, 403), f"HTTP {st}")
        st, body = rest("POST", "/rpc/create_profile_version", {"p_career_brief": {}}, B)
        check("T21 B refused by owner functions (NOT_OWNER)", st >= 400 and "NOT_OWNER" in str(body), f"HTTP {st}")
        st, body = rest("POST", "/rpc/approve_package", {"p_package_id": str(uuid.uuid4()), "p_expected_package_sha256": "a" * 64, "p_expected_cv_sha256": "a" * 64, "p_expected_answers_sha256": "a" * 64, "p_package_version": 1, "p_execution_mode": "assisted", "p_explicit_confirm": True, "p_consent_text": "consent text here"}, B)
        check("T21 B cannot approve (NOT_OWNER)", st >= 400 and "NOT_OWNER" in str(body), f"HTTP {st}")
        st, body = rest("POST", "/rpc/enqueue_work_item", {"p_kind": "execute_application", "p_payload": {}, "p_idempotency_key": "x"}, A)
        check("execute_application cannot be enqueued by the owner", st >= 400 and "KIND_NOT_ALLOWED" in str(body), f"HTTP {st}")
        st, body = rest("POST", "/approvals", {"owner_id": users["A"]["id"], "package_id": str(uuid.uuid4()), "decision": "rejected", "package_sha256": "a" * 64, "answers_sha256": "a" * 64, "cv_sha256": "a" * 64, "approved_by": users["A"]["id"]}, A)
        check("owner cannot insert approvals directly", st in (401, 403, 400, 409), f"HTTP {st}")

        # ---- 5. storage (T22) ----
        st, reg = rest("POST", "/rpc/register_candidate_document", {"p_kind": "original_cv", "p_content_type": "application/pdf", "p_size_bytes": 1024, "p_label": "hosted-check"}, A)
        object_key = reg[0]["storage_key"] if st == 200 and isinstance(reg, list) and reg else None
        check("A registers a document (DB-assigned opaque key)", object_key is not None and object_key.startswith(users["A"]["id"] + "/"), f"HTTP {st}")
        pdf = b"%PDF-1.4\n% synthetic hosted-check document, not a CV\n%%EOF\n"
        st, body = anon.call("POST", f"/storage/v1/object/upload/sign/candidate-originals/{object_key}", {}, A)
        up_token = body.get("token") if isinstance(body, dict) else None
        if not up_token and isinstance(body, dict) and "url" in body:
            up_token = body["url"].split("token=")[-1]
        check("A obtains signed upload URL for its own key", st == 200 and bool(up_token), f"HTTP {st}")
        st, body = anon.call("PUT", f"/storage/v1/object/upload/sign/candidate-originals/{object_key}?token={up_token}", pdf, A, {"Content-Type": "application/pdf"})
        check("A uploads via signed URL", st == 200, f"HTTP {st} {str(body)[:80]}")
        st, body = anon.call("POST", f"/storage/v1/object/sign/candidate-originals/{object_key}", {"expiresIn": 3}, A)
        signed = body.get("signedURL") if isinstance(body, dict) else None
        check("A creates a 3 s signed download URL", st == 200 and bool(signed), f"HTTP {st}")
        st, body = anon.call("GET", "/storage/v1" + signed) if signed else (0, b"")
        check("signed URL works before expiry", st == 200 and body.startswith(b"%PDF"), f"HTTP {st}")
        time.sleep(5)
        st, body = anon.call("GET", "/storage/v1" + signed) if signed else (0, b"")
        check("T22 signed URL denied after expiry", st in (400, 401, 403, 404), f"HTTP {st}")
        st, body = anon.call("GET", f"/storage/v1/object/public/candidate-originals/{object_key}")
        check("T22 public URL denied (private bucket)", st in (400, 401, 403, 404), f"HTTP {st}")
        st, body = anon.call("POST", f"/storage/v1/object/sign/candidate-originals/{object_key}", {"expiresIn": 60}, B)
        check("T21 B cannot sign A's object", st in (400, 401, 403, 404), f"HTTP {st}")
        st, body = anon.call("GET", f"/storage/v1/object/authenticated/candidate-originals/{object_key}", None, B)
        check("T21 B cannot download A's object", st in (400, 401, 403, 404), f"HTTP {st}")
        st, body = anon.call("POST", f"/storage/v1/object/upload/sign/candidate-originals/{users['B']['id']}/{uuid.uuid4()}.pdf", {}, B)
        check("B (not owner) cannot even mint an upload URL", st in (400, 401, 403, 404), f"HTTP {st}")

        # ---- worker against hosted, inside the owner window (heartbeat + drain of one system work item) ----
        # a minimal environment: nothing inherited from the caller's shell (no production variables can leak in)
        wenv = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8",
                "SUPABASE_DATABASE_URL": dsn, "SUBMISSION_MODE": "disabled", "WORKER_MODE": "dry_run", "MODEL_CALLS_ENABLED": "false",
                "ENABLE_REAL_JOB_FETCH": "false", "DAILY_APPLICATION_LIMIT": "0", "EMAIL_DELIVERY_MODE": "disabled",
                "WORKER_ID": f"hosted-check-{tag}"}
        py = str(ROOT / "agents" / ".venv" / "bin" / "python")
        r = subprocess.run([py, "-m", "internpilot.worker", "--once", "heartbeat"], cwd=ROOT / "agents", env=wenv, capture_output=True, text=True, timeout=120, check=False)
        check("worker heartbeat against hosted DB", r.returncode == 0 and "heartbeat recorded" in r.stdout, f"exit {r.returncode}")
        conn.execute("select public.enqueue_system_work(%s,'heartbeat','{}'::jsonb,%s)", (users["A"]["id"], f"hb:{tag}"))
        try:
            conn.execute("select public.enqueue_system_work(%s,'execute_application','{}'::jsonb,%s)", (users["A"]["id"], f"exec:{tag}"))
            check("execute_application refused via system enqueue (hosted)", False, "no error raised")
        except psycopg.Error as e:
            check("execute_application refused via system enqueue (hosted)", "SUBMISSION_DISABLED" in str(e), str(e).splitlines()[0][:80])
        r = subprocess.run([py, "-m", "internpilot.worker", "--once", "drain"], cwd=ROOT / "agents", env=wenv, capture_output=True, text=True, timeout=120, check=False)
        wi = conn.execute("select status from public.work_items where owner_id = %s and kind = 'heartbeat'", (users["A"]["id"],)).fetchone()
        check("worker drains a queued heartbeat item", r.returncode == 0 and wi is not None and wi[0] == "succeeded", f"exit {r.returncode} status={wi[0] if wi else None}")
        hb = conn.execute("select count(*) from public.agent_runs where owner_id = %s and run_type = 'heartbeat'", (users["A"]["id"],)).fetchone()[0]
        check("heartbeat rows recorded in agent_runs", hb >= 1, f"rows={hb}")

        return 0 if all(ok for _, ok, _ in RESULTS) else 1
    finally:
        # ---- 6. cleanup (disposable project): object, rows, users; restore previous owner ----
        try:
            if object_key:
                admin.call("DELETE", "/storage/v1/object/candidate-originals", {"prefixes": [object_key]}, token=secret)
            if created_ids:
                ids = tuple(uuid.UUID(i) for i in created_ids)
                with conn.transaction():
                    conn.execute("alter table public.audit_events disable trigger trg_audit_immutable")
                    conn.execute("delete from public.audit_events where owner_id = any(%s)", (list(ids),))
                    conn.execute("alter table public.audit_events enable trigger trg_audit_immutable")
                conn.execute("delete from public.app_owner")
                if prev_owner and prev_owner not in created_ids:
                    conn.execute("insert into public.app_owner(owner_id) values (%s)", (prev_owner,))
                for i in created_ids:
                    admin.call("DELETE", f"/auth/v1/admin/users/{i}", token=secret)
            left = conn.execute("select count(*) from auth.users where email like %s", (f"p1-rls-%-{tag}@example.test",)).fetchone()[0]
            print(f"      cleanup: test users remaining={left}; app_owner restored={'yes' if prev_owner else 'n/a (was empty)'}")
        except Exception as e:  # noqa: BLE001
            print("      cleanup problem:", str(e)[:200])
        conn.close()
        failed = [n for n, ok, _ in RESULTS if not ok]
        print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed" + (": " + ", ".join(failed) if failed else ""))


if __name__ == "__main__":
    sys.exit(main())
