"""Applies the PROPOSED migration db/proposals/007_internpilot2_pipeline.proposed.sql on top of the migrated local schema
(never hosted) and checks the rules the database enforces for the InternPilot 2.0 pipeline:

- the proposal is additive: it drops, truncates, deletes and alters nothing that exists
- the allowed transitions in the database are exactly those of internpilot.pipeline.state
- a state changes only through pipeline_transition(); owner-only targets and overrides need the signed-in owner
- a submission needs the owner's own statement, never follows from an apply-link click, and is final
- a mandatory eligibility conflict cannot be shortlisted; evidence and reasons are required; retries are idempotent
- events, snapshots, attempts and profile versions are append-only; the browser role cannot write the tables
- history import is idempotent and never writes a submission
- the compensating script removes exactly what 007 created and refuses to drop an owner-confirmed submission
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import uuid
from datetime import date
from pathlib import Path

import psycopg
import pytest

from internpilot.history.manifest import HistoryError, HistoryManifest, apply_plan, import_plan
from internpilot.pipeline.state import OVERRIDES, OWNER_ONLY_TARGETS, TRANSITIONS
from internpilot.privileges import grant_model

REPO = Path(__file__).resolve().parents[3]
P007 = REPO / "db" / "proposals" / "007_internpilot2_pipeline.proposed.sql"
R007 = REPO / "db" / "proposals" / "007_rollback.proposed.sql"
O = uuid.UUID("abababab-1111-4111-8111-abababababab")
STRANGER = uuid.UUID("cdcdcdcd-2222-4222-8222-cdcdcdcdcdcd")
NEW_TABLES = {"pipeline_transitions", "opportunity_pipeline", "opportunity_events", "job_snapshots", "notification_attempts",
              "candidate_screening_profiles"}


BEFORE: dict[int, dict[str, list[str]]] = {}


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def as_owner(c, user=O):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(user),))


def as_service(c):
    c.execute("reset role")
    c.execute("select set_config('request.jwt.claim.sub', '', true)")


def catalogue(c) -> dict[str, list[str]]:
    return {
        "tables": [r[0] for r in c.execute("select relname from pg_class where relnamespace='public'::regnamespace and relkind in ('r','v') order by 1")],
        "functions": [r[0] for r in c.execute("select proname || '(' || pg_get_function_identity_arguments(oid) || ')' from pg_proc where pronamespace='public'::regnamespace order by 1")],
        "triggers": [r[0] for r in c.execute("select tgname from pg_trigger where not tgisinternal order by 1")],
        "policies": [r[0] for r in c.execute("select policyname from pg_policies where schemaname='public' order by 1")],
    }


@pytest.fixture()
def conn(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id,email) values (%s,'o@example.test'),(%s,'s@example.test') on conflict do nothing", (O, STRANGER))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        BEFORE[id(c)] = catalogue(c)
        c.execute(P007.read_text())
        yield c
        c.rollback()
        BEFORE.pop(id(c), None)


def job(c, n: int = 1) -> uuid.UUID:
    src = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture',%s) returning id", (O, f"src{n}")).fetchone()[0]
    return c.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url)"
        " values (%s,%s,%s,%s,'Acme Pay','Product Intern','https://job-boards.greenhouse.io/acme/jobs/1') returning id",
        (O, src, f"ext{n}", f"fixture:acme:{n}")).fetchone()[0]


def go(c, job_id, to, payload=None, key=None):
    return c.execute("select public.pipeline_transition(%s,%s,%s::jsonb,%s)", (job_id, to, json.dumps(payload or {}), key or h(f"{job_id}{to}{payload}"))).fetchone()[0]


def refuse(c, sql, params, contains):
    c.execute("savepoint sp")
    try:
        c.execute(sql, params)
    except psycopg.Error as e:
        c.execute("rollback to savepoint sp")
        assert contains in str(e), f"expected {contains!r}, got {e}"
        return
    raise AssertionError(f"expected {contains!r} from: {sql}")


def to_shortlisted(c, j):
    c.execute("select public.pipeline_register(%s)", (j,))
    go(c, j, "JD_VERIFIED", {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"})
    go(c, j, "EVALUATED", {"evaluation_sha256": h("ev")})
    go(c, j, "SHORTLISTED", {"evaluation_sha256": h("ev")})


def to_ready(c, j):
    to_shortlisted(c, j)
    go(c, j, "CV_DRAFTED", {"resume_version": 1})
    go(c, j, "QA_PASSED", {"resume_version": 1, "cv_sha256": h("cv"), "qa_report_sha256": h("qa")})
    go(c, j, "READY_FOR_OWNER_REVIEW", {"resume_version": 1, "cv_sha256": h("cv")})


def test_proposal_is_additive():
    sql = P007.read_text()
    spec = importlib.util.spec_from_file_location("p2_hosted_validate", REPO / "scripts" / "p2_hosted_validate.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.additive_violations(sql, set()) == []                       # the repository's own additive check
    code = "\n".join(line.split("--")[0] for line in sql.splitlines())
    assert not re.search(r"\bdrop\b|\bdelete\s+from\b|\btruncate\s+(?:table\s+)?public\b", code, re.IGNORECASE)
    altered = set(re.findall(r"alter\s+table\s+public\.(\w+)", code, re.IGNORECASE))
    assert altered <= NEW_TABLES and "create or replace function public.require_owner" not in code
    for existing in ("applications", "approvals", "resume_versions", "notifications", "jobs", "prior_opportunities", "evidence_facts"):
        assert not re.search(rf"(?:alter|update|insert\s+into)\s+(?:table\s+)?public\.{existing}\b", code, re.IGNORECASE)


def test_only_new_objects_are_created_and_rollback_restores_the_catalogue(conn):
    before, after = BEFORE[id(conn)], catalogue(conn)
    assert set(after["tables"]) - set(before["tables"]) == NEW_TABLES
    assert set(before["tables"]) <= set(after["tables"]) and set(before["functions"]) <= set(after["functions"])
    assert set(before["triggers"]) <= set(after["triggers"]) and set(before["policies"]) <= set(after["policies"])
    assert conn.execute("select count(*) from pg_proc where pronamespace='public'::regnamespace and prosecdef"
                        " and not coalesce(array_to_string(proconfig, ','), '') like '%search_path%'").fetchone()[0] == 0
    conn.execute(R007.read_text())
    assert catalogue(conn) == before


def test_database_transitions_match_the_state_machine(conn):
    rows = conn.execute("select from_state, to_state, owner_only, is_override from public.pipeline_transitions").fetchall()
    assert {(a, b) for a, b, _, _ in rows} == {(a.value, b.value) for a, targets in TRANSITIONS.items() for b in targets}
    assert {(a, b) for a, b, o, _ in rows if o} == {(a.value, b.value) for a, ts in TRANSITIONS.items() for b in ts if b in OWNER_ONLY_TARGETS}
    assert {(a, b) for a, b, _, ov in rows if ov} == {(a.value, b.value) for a, b in OVERRIDES}


def test_state_changes_only_through_the_function_with_evidence(conn):
    j = job(conn)
    assert conn.execute("select public.pipeline_register(%s)", (j,)).fetchone()[0] is True
    assert conn.execute("select public.pipeline_register(%s)", (j,)).fetchone()[0] is False        # idempotent
    refuse(conn, "update public.opportunity_pipeline set state='SHORTLISTED' where job_id=%s", (j,), "PIPELINE_DIRECT_UPDATE")
    refuse(conn, "insert into public.opportunity_pipeline(owner_id, job_id, state) values (%s,%s,'QA_PASSED')", (O, job(conn, 2)), "PIPELINE_INITIAL_STATE")
    refuse(conn, "select public.pipeline_transition(%s,'JD_VERIFIED','{}'::jsonb,%s)", (j, h("a")), "EVIDENCE_REQUIRED")
    refuse(conn, "select public.pipeline_transition(%s,'SHORTLISTED','{}'::jsonb,%s)", (j, h("b")), "INVALID_TRANSITION")
    refuse(conn, "select public.pipeline_transition(%s,'SOURCE_LIMITED','{\"reason\":\"short\"}'::jsonb,%s)", (j, h("c")), "REASON_REQUIRED")
    payload = {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"}
    assert go(conn, j, "JD_VERIFIED", payload, h("k1"))["applied"] is True
    assert go(conn, j, "JD_VERIFIED", payload, h("k1"))["applied"] is False                        # idempotent retry
    assert conn.execute("select state from public.opportunity_pipeline where job_id=%s", (j,)).fetchone()[0] == "JD_VERIFIED"
    assert conn.execute("select count(*) from public.opportunity_events where job_id=%s", (j,)).fetchone()[0] == 2
    conn.execute("update public.opportunity_pipeline set score=81.5, eligibility='clear' where job_id=%s", (j,))   # non-state fields are plain data


def test_owner_decisions_need_the_owner_and_a_submission_needs_a_statement(conn):
    j = job(conn)
    to_ready(conn, j)
    refuse(conn, "select public.pipeline_transition(%s,'OWNER_REVIEWED',%s::jsonb,%s)",
           (j, json.dumps({"resume_version": 1, "cv_sha256": h("cv")}), h("s1")), "OWNER_REQUIRED")        # the worker cannot review
    as_owner(conn, STRANGER)
    refuse(conn, "select public.pipeline_transition(%s,'OWNER_REVIEWED','{}'::jsonb,%s)", (j, h("s2")), "NOT_OWNER")
    as_service(conn)
    as_owner(conn)
    assert go(conn, j, "OWNER_REVIEWED", {"resume_version": 1, "cv_sha256": h("cv")})["actor"] == "owner"
    # opening the employer's page is an event; it never changes the state
    assert conn.execute("select public.pipeline_event(%s,'apply_link_opened','{}'::jsonb,%s)", (j, h("click"))).fetchone()[0] is True
    assert conn.execute("select state from public.opportunity_pipeline where job_id=%s", (j,)).fetchone()[0] == "OWNER_REVIEWED"
    confirmed = {"owner_statement": "I submitted this application myself on the employer site", "confirmed_at": "2026-11-20T03:00:00+00:00"}
    for bad in ({**confirmed, "trigger": "apply_link_opened"}, {**confirmed, "inferred": True}, {**confirmed, "owner_statement": "yes"}):
        refuse(conn, "select public.pipeline_transition(%s,'SUBMITTED_USER_CONFIRMED',%s::jsonb,%s)", (j, json.dumps(bad), h(str(bad))), "SUBMISSION_NOT_CONFIRMED")
    refuse(conn, "select public.pipeline_event(%s,'submitted','{}'::jsonb,%s)", (j, h("e")), "UNKNOWN_EVENT")
    go(conn, j, "SUBMITTED_USER_CONFIRMED", confirmed)
    refuse(conn, "select public.pipeline_transition(%s,'CLOSED','{\"reason\":\"posting closed today\"}'::jsonb,%s)", (j, h("z")), "TERMINAL_STATE")
    as_service(conn)
    refuse(conn, R007.read_text(), None, "ROLLBACK_REFUSED")                                               # an owner statement is never dropped silently


def test_hard_conflict_cannot_be_shortlisted_and_overrides_need_a_reason(conn):
    j = job(conn)
    conn.execute("select public.pipeline_register(%s)", (j,))
    go(conn, j, "JD_VERIFIED", {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"})
    go(conn, j, "EVALUATED", {"evaluation_sha256": h("ev")})
    go(conn, j, "NEEDS_CONFIRMATION", {"reason": "mandatory skill not on the verified record"})
    refuse(conn, "select public.pipeline_transition(%s,'SHORTLISTED',%s::jsonb,%s)",
           (j, json.dumps({"evaluation_sha256": h("ev"), "reason": "the employer confirmed it is fine"}), h("o1")), "OWNER_REQUIRED")
    as_owner(conn)
    refuse(conn, "select public.pipeline_transition(%s,'SHORTLISTED',%s::jsonb,%s)", (j, json.dumps({"evaluation_sha256": h("ev")}), h("o2")), "REASON_REQUIRED")
    as_service(conn)
    conn.execute("update public.opportunity_pipeline set hard_conflict = true where job_id=%s", (j,))
    as_owner(conn)
    refuse(conn, "select public.pipeline_transition(%s,'SHORTLISTED',%s::jsonb,%s)",
           (j, json.dumps({"evaluation_sha256": h("ev"), "reason": "I want this one anyway"}), h("o3")), "HARD_ELIGIBILITY_CONFLICT")
    as_service(conn)
    conn.execute("update public.opportunity_pipeline set hard_conflict = false where job_id=%s", (j,))
    as_owner(conn)
    assert go(conn, j, "SHORTLISTED", {"evaluation_sha256": h("ev"), "reason": "the employer confirmed it is fine"})["applied"] is True


def test_append_only_tables_and_browser_privileges(conn):
    j = job(conn)
    to_shortlisted(conn, j)
    refuse(conn, "update public.opportunity_events set actor='owner' where job_id=%s", (j,), "IMMUTABLE_ROW")
    refuse(conn, "delete from public.opportunity_events where job_id=%s", (j,), "IMMUTABLE_ROW")
    conn.execute("insert into public.job_snapshots(owner_id, job_id, observed_at, listed, change_kind, content_sha256, source_url)"
                 " values (%s,%s,now(),true,'new',%s,'https://x.example/j')", (O, j, h("c")))
    refuse(conn, "update public.job_snapshots set listed=false where job_id=%s", (j,), "IMMUTABLE_ROW")
    n = conn.execute("insert into public.notifications(owner_id, dedupe_key, channel, kind) values (%s,'k','email','daily_digest') returning id", (O,)).fetchone()[0]
    conn.execute("insert into public.notification_attempts(owner_id, notification_id, attempt, outcome, delivery_mode) values (%s,%s,1,'attempted','dry_run'),(%s,%s,1,'sent','dry_run')", (O, n, O, n))
    refuse(conn, "update public.notification_attempts set outcome='failed' where notification_id=%s", (n,), "IMMUTABLE_ROW")
    as_owner(conn)
    profile = {"schema_version": "1.0", "availability_start": "2027-01-01", "availability_end": "2027-06-30", "verified_languages": ["English"]}
    v1 = conn.execute("select public.save_screening_profile(%s::jsonb,%s)", (json.dumps(profile), h("p1"))).fetchone()[0]
    assert v1 == 1 and conn.execute("select public.save_screening_profile(%s::jsonb,%s)", (json.dumps(profile), h("p1"))).fetchone()[0] == 1
    assert conn.execute("select public.save_screening_profile(%s::jsonb,%s)", (json.dumps({**profile, "remote_ok": True}), h("p2"))).fetchone()[0] == 2
    refuse(conn, "select public.save_screening_profile(%s::jsonb,%s)", (json.dumps({"schema_version": "1.0"}), h("p3")), "violates check constraint")
    assert conn.execute("select count(*) from public.opportunity_pipeline").fetchone()[0] == 1          # the owner can read
    for sql in ("insert into public.opportunity_pipeline(owner_id, job_id) values (%s,%s)", "insert into public.opportunity_events(owner_id, job_id, event_type, actor, idempotency_key) values (%s,%s,'state_changed','owner','0123456789abcdef')"):
        refuse(conn, sql, (O, j), "permission denied")
    as_owner(conn, STRANGER)
    assert conn.execute("select count(*) from public.opportunity_pipeline").fetchone()[0] == 0          # nobody else can
    refuse(conn, "select public.pipeline_register(%s)", (j,), "NOT_OWNER")


def manifest() -> HistoryManifest:
    rec = {"group": "g", "employer": "Acme Pay", "provenance": ["synthetic test manifest"]}
    return HistoryManifest.model_validate({
        "schema_version": "1.0", "manifest_version": "t1", "generated_on": date(2026, 11, 18), "baseline": {"SUBMITTED_USER_CONFIRMED": 1},
        "records": [
            {**rec, "record_id": "SYN-01", "role_title": "Product Intern", "status": "SUBMITTED_USER_CONFIRMED", "requisition_id": "1",
             "posting_url": "https://job-boards.greenhouse.io/acme/jobs/1", "owner_confirmation": {"reported_on": "2026-11-16", "channel": "chat"},
             "files": [{"path": "a/cv.pdf", "sha256": h("pdf"), "bytes": 3, "kind": "cv_pdf"}]},
            {**rec, "record_id": "SYN-02", "role_title": "Growth Intern", "status": "CV_PREPARED_NOT_SUBMITTED",
             "files": [{"path": "b/cv.pdf", "sha256": h("pdf2"), "bytes": 4, "kind": "cv_pdf"}]},
            {**rec, "record_id": "SYN-03", "role_title": "Data Analyst Intern", "status": "EXCLUDED", "exclusion_reason": "LANGUAGE REQUIREMENT NOT MET"},
        ]})


def test_history_import_is_idempotent_and_never_writes_a_submission(conn):
    plan = import_plan(manifest())
    first, second = apply_plan(conn, O, plan), apply_plan(conn, O, plan)
    assert first == {"rows": 3, "inserted": 3, "already_present": 0} and second == {"rows": 3, "inserted": 0, "already_present": 3}
    rows = conn.execute("select source_ref, research_stage, submission_state, submitted_on from public.prior_opportunities where owner_id=%s order by 1", (O,)).fetchall()
    assert rows == [("SYN-01", "cv_drafted", "unknown", None), ("SYN-02", "cv_drafted", "unknown", None), ("SYN-03", "researched", "unknown", None)]
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0
    assert conn.execute("select count(*) from public.import_batches where owner_id=%s", (O,)).fetchone()[0] == 1
    tampered = {**plan, "rows": [{**plan["rows"][0], "submission_state": "submitted"}]}
    with pytest.raises(HistoryError, match="never writes a submission"):
        apply_plan(conn, O, tampered)
    # the owner confirms a reported submission in the app, with the date and a statement: the existing rule is unchanged
    as_owner(conn)
    pid = conn.execute("select id from public.prior_opportunities where source_ref='SYN-01'").fetchone()[0]
    conn.execute("select public.record_prior_submission(%s,%s,null,%s)", (pid, date(2026, 11, 16), "Submitted by me on the employer site"))
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 1


# ---- P4.1 review of the proposal (18 Nov 2026) --------------------------------------------------------------------

def test_events_keep_the_order_in_which_the_database_recorded_them(conn):
    j = job(conn)
    to_ready(conn, j)                                                   # one transaction: every event has the same time
    rows = conn.execute("select to_state, occurred_at from public.opportunity_events where job_id=%s order by seq", (j,)).fetchall()
    assert [r[0] for r in rows] == ["DISCOVERED", "JD_VERIFIED", "EVALUATED", "SHORTLISTED", "CV_DRAFTED", "QA_PASSED", "READY_FOR_OWNER_REVIEW"]
    assert len({r[1] for r in rows}) == 1                              # so the time alone could not order them


def test_the_worker_role_writes_evaluation_fields_only(conn):
    j, spare = job(conn, 1), job(conn, 2)
    to_shortlisted(conn, j)
    conn.execute("set local role service_role")
    if grant_model(conn) != "legacy":
        # 007 still takes service_role's SELECT on opportunity_pipeline (needed by UPDATE ... WHERE) from the legacy
        # default; on a 2026-default project or after proposal 009 that grant does not exist. The explicit 007 GRANT
        # plan is G-D preparation (docs/v2/13 section 5.4). Strict on purpose: once 007 grants it, this raises no error
        # and the test fails until this branch is removed.
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update public.opportunity_pipeline set score = 70.0 where job_id=%s", (j,))
        pytest.xfail("007 relies on legacy default grants for service_role (G-D GRANT plan pending)")
    conn.execute("update public.opportunity_pipeline set score = 70.0, conditions = '[\"x\"]'::jsonb where job_id=%s", (j,))
    refuse(conn, "update public.opportunity_pipeline set state='CV_DRAFTED' where job_id=%s", (j,), "permission denied")
    refuse(conn, "update public.opportunity_pipeline set job_id=%s where job_id=%s", (spare, j), "permission denied")
    refuse(conn, "delete from public.opportunity_pipeline where job_id=%s", (j,), "permission denied")
    refuse(conn, "insert into public.opportunity_pipeline(owner_id, job_id) values (%s,%s)", (O, spare), "permission denied")
    as_service(conn)
    assert conn.execute("select public.pipeline_register(%s)", (spare,)).fetchone()[0] is True       # through the function only


def test_a_direct_update_cannot_impersonate_the_owner_or_repoint_a_row(conn):
    j = job(conn)
    to_ready(conn, j)
    conn.execute("select set_config('internpilot.transition_key', 'spoofed-key-0000001', true)")   # a table-owner session
    refuse(conn, "update public.opportunity_pipeline set state='OWNER_REVIEWED' where job_id=%s", (j,), "OWNER_REQUIRED")
    refuse(conn, "update public.opportunity_pipeline set state='SUBMITTED_USER_CONFIRMED' where job_id=%s", (j,), "INVALID_TRANSITION")
    refuse(conn, "update public.opportunity_pipeline set owner_id=%s where job_id=%s", (STRANGER, j), "PIPELINE_KEY_CHANGE")


def test_an_idempotency_key_cannot_be_reused_for_a_different_change(conn):
    j1, j2 = job(conn, 1), job(conn, 2)
    for j in (j1, j2):
        conn.execute("select public.pipeline_register(%s)", (j,))
    pay = {"source_url": "https://x.example/j", "snapshot_sha256": h("jd"), "verified_at": "2026-11-19T01:00:00+00:00"}
    assert go(conn, j1, "JD_VERIFIED", pay, key="k" * 20)["applied"] is True
    assert go(conn, j1, "JD_VERIFIED", pay, key="k" * 20)["applied"] is False                   # a retry of the same change
    refuse(conn, "select public.pipeline_transition(%s,'JD_VERIFIED',%s::jsonb,%s)", (j2, json.dumps(pay), "k" * 20), "IDEMPOTENCY_KEY_REUSED")
    assert conn.execute("select public.pipeline_event(%s,'apply_link_opened','{}'::jsonb,%s)", (j1, "e" * 20)).fetchone()[0] is True
    assert conn.execute("select public.pipeline_event(%s,'apply_link_opened','{}'::jsonb,%s)", (j1, "e" * 20)).fetchone()[0] is False
    refuse(conn, "select public.pipeline_event(%s,'apply_link_opened','{}'::jsonb,%s)", (j2, "e" * 20), "IDEMPOTENCY_KEY_REUSED")


def test_a_delivery_attempt_belongs_to_the_owner_of_its_notification(conn):
    n = conn.execute("insert into public.notifications(owner_id, dedupe_key, channel, kind, status) values (%s,%s,'email','daily_digest','sent')"
                     " returning id", (O, "d" * 20)).fetchone()[0]
    conn.execute("insert into public.notification_attempts(owner_id, notification_id, attempt, outcome, delivery_mode) values (%s,%s,1,'sent','dry_run')", (O, n))
    refuse(conn, "insert into public.notification_attempts(owner_id, notification_id, attempt, outcome, delivery_mode) values (%s,%s,2,'sent','dry_run')",
           (STRANGER, n), "OWNER_MISMATCH")


def test_a_job_with_pipeline_history_cannot_be_deleted_and_other_jobs_still_can(conn):
    plain, tracked = job(conn, 1), job(conn, 2)
    conn.execute("select public.pipeline_register(%s)", (tracked,))
    conn.execute("delete from public.jobs where id=%s", (plain,))                 # unchanged for jobs outside the pipeline
    refuse(conn, "delete from public.jobs where id=%s", (tracked,), "violates foreign key constraint")


def test_the_proposal_is_re_runnable_and_rollback_then_reapply_works(conn):
    once, n = catalogue(conn), conn.execute("select count(*) from public.pipeline_transitions").fetchone()[0]
    conn.execute(P007.read_text())                                              # a second apply changes nothing
    assert catalogue(conn) == once and conn.execute("select count(*) from public.pipeline_transitions").fetchone()[0] == n
    conn.execute(R007.read_text())
    assert catalogue(conn) == BEFORE[id(conn)]
    conn.execute(P007.read_text())
    assert catalogue(conn) == once
