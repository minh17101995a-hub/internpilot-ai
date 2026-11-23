"""P4.4 G-A: migration 007 validation (items 1-8 of the brief) and proposal 008, on the local throwaway database.

The checks come from `internpilot.dbcheck`, the module the staging validator runs on the disposable project in G-D, so
the staging evidence is produced by code exercised here first. Everything runs in one transaction that is rolled back.
Synthetic identities only. Permissions are never weakened to make a test pass.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

import psycopg
import pytest

from internpilot import dbcheck, release

REPO = Path(__file__).resolve().parents[3]
P008 = REPO / "db" / "proposals" / "008_upload_verification.proposed.sql"
R008 = REPO / "db" / "proposals" / "008_rollback.proposed.sql"
O = uuid.UUID("abababab-3333-4333-8333-abababababab")
STRANGER = uuid.UUID("cdcdcdcd-4444-4444-8444-cdcdcdcdcdcd")


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _clear_claims(c):
    c.execute("select set_config('request.jwt.claim.sub', '', true), set_config('request.jwt.claim.role', '', true), "
              "set_config('request.jwt.claims', '', true)")


def _api_session(c):
    """PostgREST connects as `authenticator` (no superuser, no BYPASSRLS) and switches role per request."""
    c.execute("reset session authorization")
    if not c.execute("select 1 from pg_roles where rolname = 'authenticator'").fetchone():
        c.execute("create role authenticator noinherit nologin")
        c.execute("grant anon, authenticated, service_role to authenticator")
    c.execute("set local session authorization authenticator")


def as_owner(c, user=O, *, modern: bool = False):
    _api_session(c)
    c.execute("set local role authenticated")
    _clear_claims(c)
    if modern:   # what PostgREST sets today: one JSON setting, no per-claim settings
        c.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": str(user), "role": "authenticated"}),))
    else:
        c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user),))


def as_anon(c):
    _api_session(c)
    c.execute("set local role anon")
    _clear_claims(c)


def as_worker(c):
    """The worker's direct connection: the database owner role, no JWT."""
    c.execute("reset session authorization")
    c.execute("reset role")
    _clear_claims(c)


def as_service_api(c, *, modern: bool):
    """service_role through the Data API with the secret key: legacy per-claim setting, or today's JSON claims."""
    _api_session(c)
    c.execute("set local role service_role")
    _clear_claims(c)
    if modern:
        c.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"role": "service_role"}),))
    else:
        c.execute("select set_config('request.jwt.claim.role', 'service_role', true)")


def refuse(c, sql, params, contains):
    c.execute("savepoint sp")
    try:
        c.execute(sql, params)
    except psycopg.Error as e:
        c.execute("rollback to savepoint sp")
        assert contains in str(e), f"expected {contains!r}, got {e}"
        return
    raise AssertionError(f"expected {contains!r} from: {sql}")


@pytest.fixture()
def base(pg_dsn):
    """001-006 plus synthetic candidate and application records that 007 must never change."""
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id,email) values (%s,'o3@example.test'),(%s,'s3@example.test') on conflict do nothing", (O, STRANGER))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        src = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture','p44') returning id", (O,)).fetchone()[0]
        c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url)"
                  " values (%s,%s,'e1','fixture:p44:1','Acme Pay','Product Intern','https://job-boards.greenhouse.io/acme/jobs/1')", (O, src))
        for status in ("pending", "uploaded"):
            c.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, size_bytes, status, uploaded_at)"
                      " values (%s,'candidate-originals',%s,'original_cv','application/pdf',1024,%s, case when %s='uploaded' then now() end)",
                      (O, f"{O}/{uuid.uuid4()}.pdf", status, status))
        c.execute("select public.log_audit(%s,'system','p44_fixture','fixture',null,'{}'::jsonb)", (O,))
        yield c
        c.rollback()


def job(c, n: int) -> uuid.UUID:
    src = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture',%s) returning id", (O, f"s{n}")).fetchone()[0]
    return c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url)"
                     " values (%s,%s,%s,%s,'Acme Pay','Product Intern','https://job-boards.greenhouse.io/acme/jobs/2') returning id",
                     (O, src, f"x{n}", f"fixture:p44:job{n}")).fetchone()[0]


def go(c, j, to, payload=None, key=None):
    return c.execute("select public.pipeline_transition(%s,%s,%s::jsonb,%s)",
                     (j, to, json.dumps(payload or {}), key or h(f"{j}{to}{payload}"))).fetchone()[0]


def to_ready(c, j):
    c.execute("select public.pipeline_register(%s)", (j,))
    go(c, j, "JD_VERIFIED", {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"})
    go(c, j, "EVALUATED", {"evaluation_sha256": h("ev")})
    go(c, j, "SHORTLISTED", {"evaluation_sha256": h("ev")})
    go(c, j, "CV_DRAFTED", {"resume_version": 1})
    go(c, j, "QA_PASSED", {"resume_version": 1, "cv_sha256": h("cv"), "qa_report_sha256": h("qa")})
    go(c, j, "READY_FOR_OWNER_REVIEW", {"resume_version": 1, "cv_sha256": h("cv")})


def failed(checks):
    return [f"{n}: {d}" for n, ok, d in checks if not ok]


# 1 + 2 — compatibility with 001-006 and preflight
def test_preflight_on_a_001_006_database(base, tmp_path):
    _, ok, detail = dbcheck.no_007_objects(base)
    assert ok, detail
    assert dbcheck.additive_violations(dbcheck.PROPOSAL_007.read_text()) == []
    staged = tmp_path / dbcheck.staged_007_name()
    shutil.copyfile(dbcheck.PROPOSAL_007, staged)
    assert dbcheck.staged_copy_matches(staged)
    staged.write_text(staged.read_text() + "\n-- edited\n")
    assert not dbcheck.staged_copy_matches(staged)                      # any edit to the staged copy is caught
    assert [m.name for m in sorted(dbcheck.MIGRATIONS_DIR.glob("*.sql"))] == list(dbcheck.APPLIED_MIGRATIONS)
    # the name comes from the release manifest and sorts after every applied migration: 006 and, since G-C3, 009
    assert dbcheck.staged_007_name() == release.entry("007").filename
    assert dbcheck.staged_007_name() > release.prefix("009")[-1].filename > dbcheck.APPLIED_MIGRATIONS[-1]


def test_the_additive_check_catches_destructive_statements():
    for bad in ("drop table public.jobs;", "alter table public.jobs drop column title;", "truncate public.applications;",
                "delete from public.evidence_facts;", "update public.app_owner set owner_id = null;",
                "alter table public.candidate_documents disable trigger all;"):
        assert dbcheck.additive_violations(bad), bad
    assert not dbcheck.additive_violations("create or replace function f() returns void language sql as $$ delete from x $$;")


# 3 + 4 — schema, RLS and privileges after apply
def test_schema_rls_and_privileges_after_apply(base):
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    assert not failed(dbcheck.verify_007_schema(base))
    assert not failed(dbcheck.verify_007_privileges(base))
    _, ok, detail = dbcheck.transitions_match_state_machine(base)
    assert ok, detail


# 7 + 8 — nothing outside 007 changes; existing records protected through apply, re-apply, rollback and re-apply
def test_existing_records_and_objects_are_untouched_by_apply_rollback_and_reapply(base):
    s0, r0 = dbcheck.catalogue_snapshot(base), dbcheck.records_fingerprint(base)
    assert r0["candidate_documents"][0] == 2 and r0["jobs"][0] >= 1 and r0["audit_events"][0] >= 1
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    s1 = dbcheck.catalogue_snapshot(base)
    assert dbcheck.snapshot_diff(s0, dbcheck.without_007(s1)) == []
    assert dbcheck.records_fingerprint(base) == r0
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)                                  # re-runnable: a second apply changes nothing
    assert dbcheck.snapshot_diff(s1, dbcheck.catalogue_snapshot(base)) == []
    dbcheck.apply_sql(base, dbcheck.ROLLBACK_007)
    assert dbcheck.snapshot_diff(s0, dbcheck.catalogue_snapshot(base)) == []
    assert dbcheck.records_fingerprint(base) == r0
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    assert dbcheck.snapshot_diff(s1, dbcheck.catalogue_snapshot(base)) == []
    assert dbcheck.records_fingerprint(base) == r0


# 4 — owner versus worker/service access, with both JWT claim forms
def test_owner_worker_and_service_access(base):
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    j1, j2, j3 = job(base, 1), job(base, 2), job(base, 3)
    as_worker(base)
    assert base.execute("select public.pipeline_register(%s)", (j1,)).fetchone()[0] is True
    assert base.execute("select p_actor from public.pipeline_actor()").fetchone()[0] == "system"
    as_owner(base)
    assert base.execute("select p_actor from public.pipeline_actor()").fetchone()[0] == "owner"
    as_owner(base, modern=True)                                     # today's PostgREST claim form works for the owner
    assert base.execute("select p_actor from public.pipeline_actor()").fetchone()[0] == "owner"
    as_owner(base, STRANGER)
    refuse(base, "select public.pipeline_register(%s)", (j2,), "NOT_OWNER")
    as_owner(base, STRANGER, modern=True)
    refuse(base, "select public.pipeline_register(%s)", (j2,), "NOT_OWNER")
    as_anon(base)
    refuse(base, "select public.pipeline_register(%s)", (j2,), "permission denied")
    as_service_api(base, modern=False)                              # legacy per-claim setting: a service context
    assert base.execute("select public.pipeline_register(%s)", (j2,)).fetchone()[0] is True
    as_service_api(base, modern=True)                               # JSON claims only: NOT a service context (fails closed)
    refuse(base, "select public.pipeline_register(%s)", (j3,), "UNAUTHENTICATED")


# 5 — state transitions need the right actor and their evidence
def test_transitions_need_the_owner_and_mandatory_evidence(base):
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    j = job(base, 4)
    as_worker(base)
    base.execute("select public.pipeline_register(%s)", (j,))
    refuse(base, "select public.pipeline_transition(%s,'JD_VERIFIED','{}'::jsonb,%s)", (j, h("a")), "EVIDENCE_REQUIRED")
    refuse(base, "select public.pipeline_transition(%s,'SHORTLISTED','{}'::jsonb,%s)", (j, h("b")), "INVALID_TRANSITION")
    refuse(base, "update public.opportunity_pipeline set state='SHORTLISTED' where job_id=%s", (j,), "PIPELINE_DIRECT_UPDATE")
    k = job(base, 5)
    to_ready(base, k)
    refuse(base, "select public.pipeline_transition(%s,'OWNER_REVIEWED',%s::jsonb,%s)",
           (k, json.dumps({"resume_version": 1, "cv_sha256": h("cv")}), h("c")), "OWNER_REQUIRED")


# 6 — append-only history and idempotency
def test_history_is_append_only_and_transitions_are_idempotent(base):
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    j = job(base, 6)
    as_worker(base)
    base.execute("select public.pipeline_register(%s)", (j,))
    payload = {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"}
    first = go(base, j, "JD_VERIFIED", payload, key=h("same"))
    again = go(base, j, "JD_VERIFIED", payload, key=h("same"))
    assert first.get("applied", True) is not False and again == {"applied": False, "reason": "already applied"}
    refuse(base, "select public.pipeline_transition(%s,'CLOSED','{\"reason\":\"posting closed today\"}'::jsonb,%s)", (j, h("same")), "IDEMPOTENCY_KEY_REUSED")
    refuse(base, "update public.opportunity_events set payload='{}'::jsonb where job_id=%s", (j,), "IMMUTABLE_ROW")
    refuse(base, "delete from public.opportunity_events where job_id=%s", (j,), "IMMUTABLE_ROW")
    base.execute("set local role service_role")
    refuse(base, "truncate public.opportunity_events", None, "permission denied")
    refuse(base, "delete from public.opportunity_pipeline where job_id=%s", (j,), "permission denied")
    base.execute("reset role")
    refuse(base, "delete from public.jobs where id=%s", (j,), "violates foreign key")        # history is never cascaded away


# 8 — rollback refuses while an owner-confirmed submission exists
def test_rollback_is_refused_while_an_owner_statement_exists(base):
    dbcheck.apply_sql(base, dbcheck.PROPOSAL_007)
    j = job(base, 7)
    to_ready(base, j)
    as_owner(base)
    go(base, j, "OWNER_REVIEWED", {"resume_version": 1, "cv_sha256": h("cv")})
    go(base, j, "SUBMITTED_USER_CONFIRMED", {"owner_statement": "I submitted this application myself on the employer site",
                                             "confirmed_at": "2026-11-20T03:00:00+00:00"})
    as_worker(base)
    before = dbcheck.catalogue_snapshot(base)
    refuse(base, dbcheck.ROLLBACK_007.read_text(), None, "ROLLBACK_REFUSED")
    assert dbcheck.snapshot_diff(before, dbcheck.catalogue_snapshot(base)) == []


# proposal 008 — database support for the server-side upload check
def test_008_rejects_pending_uploads_lets_the_owner_remove_them_and_sets_bucket_limits(base):
    s0, r0 = dbcheck.catalogue_snapshot(base), dbcheck.records_fingerprint(base, ("applications", "evidence_facts", "jobs"))
    base.execute(P008.read_text())
    base.execute(P008.read_text())                                       # re-runnable
    limits = dict(base.execute("select id, file_size_limit from storage.buckets").fetchall())
    assert set(limits.values()) == {10485760}
    pending, uploaded = [r[0] for r in base.execute(
        "select id from public.candidate_documents where owner_id=%s order by status", (O,)).fetchall()]
    keys = dict(base.execute("select id, storage_key from public.candidate_documents where owner_id=%s", (O,)).fetchall())
    for d in (pending, uploaded):
        base.execute("insert into storage.objects(bucket_id, name) values ('candidate-originals', %s)", (keys[d],))
    as_owner(base, STRANGER)
    refuse(base, "select public.reject_candidate_document(%s,'malformed')", (pending,), "NOT_OWNER")
    as_owner(base)
    refuse(base, "select public.reject_candidate_document(%s,'because')", (pending,), "VALIDATION")
    refuse(base, "select public.reject_candidate_document(%s,'malformed')", (uploaded,), "NOT_FOUND_OR_NOT_PENDING")
    base.execute("select public.reject_candidate_document(%s,'malformed')", (pending,))
    as_worker(base)
    assert base.execute("select status from public.candidate_documents where id=%s", (pending,)).fetchone()[0] == "failed"
    assert base.execute("select count(*) from public.audit_events where entity_id=%s and event_type='document_rejected'", (pending,)).fetchone()[0] == 1
    as_owner(base)
    gone = base.execute("delete from storage.objects where name = any(%s) returning name", ([keys[pending], keys[uploaded]],)).fetchall()
    assert [g[0] for g in gone] == [keys[pending]]                      # an uploaded document's object can never be deleted
    as_anon(base)
    refuse(base, "select public.reject_candidate_document(%s,'malformed')", (pending,), "permission denied")
    as_worker(base)
    base.execute(R008.read_text())
    assert base.execute("select to_regprocedure('public.reject_candidate_document(uuid,text)')").fetchone()[0] is None
    assert set(dict(base.execute("select id, file_size_limit from storage.buckets").fetchall()).values()) == {None}
    assert dbcheck.snapshot_diff(s0, dbcheck.catalogue_snapshot(base)) == []
    assert dbcheck.records_fingerprint(base, ("applications", "evidence_facts", "jobs")) == r0
