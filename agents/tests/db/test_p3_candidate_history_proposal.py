"""Applies the PROPOSED migration db/proposals/004_p3_candidate_history.proposed.sql to the local throwaway schema
(never to hosted Supabase) and checks the state rules the owner asked for:

- researched / cv_drafted / submission unknown / submitted / progression are distinct and constrained
- an unresolved submission never appears in confirmed_prior_applications
- a submission cannot be recorded without a receipt document or an explicit attestation
- batch idempotency, canonical-key uniqueness, prior_application_match levels, rollback refusal rules
- existing verify_fact flow still works and now records trust; browser role cannot write prior_opportunities
"""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
PROPOSAL = REPO / "db" / "proposals" / "004_p3_candidate_history.proposed.sql"
O = uuid.UUID("abababab-1111-4111-8111-abababababab")


def h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


@pytest.fixture()
def conn(pg_dsn):
    """Proposal applied inside one transaction that is rolled back at the end: the shared schema stays untouched."""
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        num = c.execute("select current_setting('server_version_num')::int").fetchone()[0]
        if num < 150000:  # explicit, named reason instead of a cryptic `unrecognized parameter "security_invoker"`
            pytest.fail(f"proposal 004 needs PostgreSQL >= 15 (security_invoker views); test server is {num // 10000}. Hosted Supabase is 17.")
        # Since 22ac329 the harness applies supabase/migrations/..._004_... itself; re-applying the (non-idempotent)
        # proposal would fail on `create policy ... already exists`. Apply the proposal only when 004 is not migrated yet.
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(PROPOSAL.read_text())
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        yield c
        c.rollback()


def as_owner(c):
    c.execute("set local role authenticated")
    c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(O),))


def as_admin(c):
    c.execute("reset role")


def seed(c):
    as_admin(c)
    b = c.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now()) returning id",
                  (O, h("pkg"))).fetchone()[0]
    rows = [("APP-001", "Beta", "product manager intern", "cv_drafted"), ("APP-002", "Beta", "data analyst intern", "researched"),
            ("APP-003", "Gamma", "ai intern", "cv_drafted")]
    ids = {}
    for ref, emp, title, stage in rows:
        ids[ref] = c.execute(
            "insert into public.prior_opportunities(owner_id, import_batch_id, source_ref, employer, employer_normalized, role_title, title_normalized,"
            " location_claimed, research_stage, source_row_sha256) values (%s,%s,%s,%s,%s,%s,%s,'Singapore',%s,%s) returning id",
            (O, b, ref, emp, emp.lower(), title.title(), title, stage, h(ref))).fetchone()[0]
    return b, ids


def test_states_are_distinct_and_unresolved_is_never_an_application(conn):
    b, ids = seed(conn)
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0
    assert conn.execute("select submission_state, progress_state from public.prior_opportunities where id=%s", (ids["APP-001"],)).fetchone() == ("unknown", "none")
    # progression without a submission is impossible (CHECK)
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("update public.prior_opportunities set progress_state='interview' where id=%s", (ids["APP-001"],))
    # 'submitted' without evidence is impossible (CHECK)
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("update public.prior_opportunities set submission_state='submitted', submitted_on=current_date where id=%s", (ids["APP-001"],))


def test_owner_cannot_record_submission_without_evidence_but_can_with_attestation(conn):
    b, ids = seed(conn)
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="EVIDENCE_REQUIRED"):
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, null, 'ok')", (ids["APP-001"],))
    conn.execute("select public.record_prior_submission(%s, date '2026-10-01', null, 'I submitted this application on the company portal on 1 Oct 2026')", (ids["APP-001"],))
    row = conn.execute("select submission_state, evidence_class, attested_at is not null from public.confirmed_prior_applications where id=%s", (ids["APP-001"],)).fetchone()
    assert row == ("submitted", "T2", True)
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 1
    conn.execute("select public.set_prior_progress(%s, 'interview', date '2026-10-15', 'first round')", (ids["APP-001"],))
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="STATE_CONFLICT"):
        with conn.transaction():
            conn.execute("select public.set_prior_progress(%s, 'interview', current_date, 'x')", (ids["APP-003"],))
    ev = conn.execute("select event_type, to_state from public.prior_opportunity_events where opportunity_id=%s order by id", (ids["APP-001"],)).fetchall()
    assert ev == [("submission_recorded", "submitted"), ("progress_set", "interview")]
    as_admin(conn)  # even a privileged role cannot rewrite history (immutable trigger); the browser role has no delete grant at all
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE_ROW"):
        with conn.transaction():
            conn.execute("delete from public.prior_opportunity_events where opportunity_id=%s", (ids["APP-001"],))


def test_browser_role_cannot_write_history_directly(conn):
    b, ids = seed(conn)
    as_owner(conn)
    assert conn.execute("select count(*) from public.prior_opportunities").fetchone()[0] == 3  # RLS select ok
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("update public.prior_opportunities set submission_state='not_submitted' where id=%s", (ids["APP-002"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction():
            conn.execute("insert into public.prior_opportunities(owner_id, employer, employer_normalized, role_title, title_normalized, research_stage, source_row_sha256) values (%s,'X','x','Y','y','researched',%s)", (O, h("x")))


def test_batch_idempotency_and_canonical_key_uniqueness(conn):
    b, ids = seed(conn)
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction():
            conn.execute("insert into public.prior_opportunities(owner_id, import_batch_id, source_ref, employer, employer_normalized, role_title, title_normalized, research_stage, source_row_sha256)"
                         " values (%s,%s,'APP-001','Beta','beta','Product Manager Intern','product manager intern','cv_drafted',%s)", (O, b, h("APP-001")))
    as_owner(conn)
    conn.execute("select public.link_prior_opportunity(%s, 'https://boards.example/jobs/1?utm=x', '1', 'greenhouse:beta:1', null)", (ids["APP-001"],))
    with pytest.raises(psycopg.errors.UniqueViolation):  # two tracker rows resolving to one requisition must be merged by the owner
        with conn.transaction():
            conn.execute("select public.link_prior_opportunity(%s, null, null, 'greenhouse:beta:1', null)", (ids["APP-002"],))
    url_norm = conn.execute("select posting_url_normalized from public.prior_opportunities where id=%s", (ids["APP-001"],)).fetchone()[0]
    assert url_norm == "https://boards.example/jobs/1"


def test_match_levels_and_dedup_semantics(conn):
    b, ids = seed(conn)
    as_owner(conn)
    conn.execute("select public.link_prior_opportunity(%s, 'https://boards.example/jobs/1', '1', 'greenhouse:beta:1', null)", (ids["APP-001"],))
    m = conn.execute("select match_level, submission_state from public.prior_application_match(%s, 'greenhouse:beta:1', null, 'beta', 'product manager intern')", (O,)).fetchall()
    assert m[0] == ("exact_key", "unknown")  # unresolved → P3 must warn ("possible prior application"), never block, never count as applied
    m = conn.execute("select match_level from public.prior_application_match(%s, null, 'https://boards.example/jobs/1', 'zzz', 'zzz')", (O,)).fetchall()
    assert m[0][0] == "exact_url"
    m = conn.execute("select match_level from public.prior_application_match(%s, null, null, 'gamma', 'ai intern')", (O,)).fetchall()
    assert m[0][0] == "probable"
    assert conn.execute("select count(*) from public.prior_application_match(%s, null, null, 'nobody', 'nothing')", (O,)).fetchone()[0] == 0
    conn.execute("select public.record_prior_submission(%s, date '2026-10-01', null, 'submitted via portal, confirmation email received')", (ids["APP-001"],))
    m = conn.execute("select match_level, submission_state from public.prior_application_match(%s, 'greenhouse:beta:1', null, 'beta', 'product manager intern')", (O,)).fetchall()
    assert m[0] == ("exact_key", "submitted")  # confirmed → P3 flags already_applied and blocks any apply queue


def test_rollback_only_removes_unverified_unreferenced_rows(conn):
    b, ids = seed(conn)
    as_admin(conn)
    p = conn.execute("insert into public.candidate_profiles(owner_id, profile_version) values (%s, 1) returning id", (O,)).fetchone()[0]
    f1 = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class, import_batch_id, source_row_sha256)"
                      " values (%s,%s,'achievement','Users 1000+','T3:cv','cv_reported','T3',%s,%s) returning id", (O, p, b, h("f1"))).fetchone()[0]
    as_owner(conn)
    out = conn.execute("select public.rollback_candidate_import(%s)", (b,)).fetchone()[0]
    assert out == {"facts": 1, "opportunities": 3}
    assert conn.execute("select status from public.import_batches where id=%s", (b,)).fetchone()[0] == "rolled_back"
    # second batch: a verified fact blocks rollback
    as_admin(conn)
    b2 = conn.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now()) returning id", (O, h("pkg2"))).fetchone()[0]
    f2 = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust, evidence_class, import_batch_id, source_row_sha256)"
                      " values (%s,%s,'experience','Lead at Acme','T3:cv','cv_reported','T3',%s,%s) returning id", (O, p, b2, h("f2"))).fetchone()[0]
    as_owner(conn)
    conn.execute("select public.verify_fact(%s, true)", (f2,))
    assert conn.execute("select trust, verified_by_owner from public.evidence_facts where id=%s", (f2,)).fetchone() == ("owner_attested", True)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="owner-verified"):
        with conn.transaction():
            conn.execute("select public.rollback_candidate_import(%s)", (b2,))
    conn.execute("select public.verify_fact(%s, false)", (f2,))
    assert conn.execute("select trust from public.evidence_facts where id=%s", (f2,)).fetchone()[0] == "cv_reported"


def test_verified_fact_requires_verification_grade_trust(conn):
    as_admin(conn)
    p = conn.execute("insert into public.candidate_profiles(owner_id, profile_version) values (%s, 1) returning id", (O,)).fetchone()[0]
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, verified_by_owner, verified_at, trust)"
                         " values (%s,%s,'skill','SQL','T3:cv',true,now(),'cv_reported')", (O, p))


def test_document_kinds_widened_and_receipt_bucket_enforced(conn):
    as_owner(conn)
    d = conn.execute("select document_id, storage_key from public.register_candidate_document('application_receipt','image/png',1000,'portal confirmation')").fetchone()
    assert d[1].endswith(".png")
    assert conn.execute("select bucket_id from public.candidate_documents where id=%s", (d[0],)).fetchone()[0] == "application-receipts"
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="images are accepted only"):
        with conn.transaction():
            conn.execute("select public.register_candidate_document('original_cv','image/png',1000,'x')")
    d2 = conn.execute("select document_id from public.register_candidate_document('prior_tailored_cv','application/pdf',1000,'prior tailored CV — not proof of submission')").fetchone()
    assert conn.execute("select bucket_id from public.candidate_documents where id=%s", (d2[0],)).fetchone()[0] == "candidate-originals"


# ---------------------------------------------------------------------------------------------------------------
# Migration rehearsal (owner's pre-deployment list). Synthetic rows only; the real package never enters a test.
# ---------------------------------------------------------------------------------------------------------------
B_OWNER = uuid.UUID("bcbcbcbc-2222-4222-8222-bcbcbcbcbcbc")


def simulate_import(c, owner, batch_sha: str, n_drafted=16, n_researched=30) -> tuple[uuid.UUID, int]:
    """What the approved import would do for the opportunities group: batch row + rows + 'imported' events, idempotent."""
    as_admin(c)
    b = c.execute("insert into public.import_batches(owner_id, kind, package_sha256, status, applied_at) values (%s,'candidate_package',%s,'applied',now())"
                  " on conflict (owner_id, package_sha256) do update set status = import_batches.status returning id", (owner, h(batch_sha))).fetchone()[0]
    inserted = 0
    for i in range(n_drafted + n_researched):
        stage = "cv_drafted" if i < n_drafted else "researched"
        row = c.execute(
            "insert into public.prior_opportunities(owner_id, import_batch_id, source_ref, employer, employer_normalized, role_title, title_normalized,"
            " location_claimed, research_stage, cv_version_ref, source_snapshot_date, source_row_sha256)"
            " values (%s,%s,%s,%s,%s,%s,%s,'Singapore',%s,%s,%s,%s) on conflict (owner_id, source_row_sha256) do nothing returning id",
            (owner, b, f"APP-{i+1:03d}", f"Employer {i%9}", f"employer {i%9}", f"Role {i}", f"role {i}", stage,
             f"CV-{i+100}" if stage == "cv_drafted" else None, "2026-10-24" if stage == "researched" else None, h(f"{batch_sha}:{i}"))).fetchone()
        if row:
            inserted += 1
            c.execute("insert into public.prior_opportunity_events(owner_id, opportunity_id, event_type, to_state, note) values (%s,%s,'imported','unknown','package row')", (owner, row[0]))
    return b, inserted


def test_rehearsal_all_46_stay_submission_unknown_and_duplicate_import_is_idempotent(conn):
    b, n1 = simulate_import(conn, O, "pkg-46")
    assert n1 == 46
    st = conn.execute("select research_stage, submission_state, progress_state, location_verified, live_status, count(*) from public.prior_opportunities"
                      " where owner_id=%s group by 1,2,3,4,5 order by 1", (O,)).fetchall()
    assert st == [("cv_drafted", "unknown", "none", False, "unknown", 16), ("researched", "unknown", "none", False, "unknown", 30)]
    assert conn.execute("select count(*) from public.confirmed_prior_applications where owner_id=%s", (O,)).fetchone()[0] == 0
    assert conn.execute("select count(*) from public.prior_opportunity_events where owner_id=%s and event_type='imported'", (O,)).fetchone()[0] == 46
    b2, n2 = simulate_import(conn, O, "pkg-46")  # same package again
    assert (b2, n2) == (b, 0)
    assert conn.execute("select count(*) from public.prior_opportunities where owner_id=%s", (O,)).fetchone()[0] == 46
    # a different package hash for the same owner is a different batch, but identical rows still dedupe on source hash
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction():
            conn.execute("insert into public.import_batches(owner_id, kind, package_sha256) values (%s,'candidate_package',%s)", (O, h("pkg-46")))


def test_rehearsal_unresolved_rows_never_reach_an_apply_ready_state(conn):
    b, _ = simulate_import(conn, O, "pkg-46")
    # the only route to the apply pipeline is public.applications, which needs an internal job + approval; history rows have no path there
    assert conn.execute("select count(*) from public.applications where owner_id=%s", (O,)).fetchone()[0] == 0
    # match on an unresolved row reports 'unknown' (P3: warn, never block, never count as applied)
    m = conn.execute("select submission_state from public.prior_application_match(%s, null, null, 'employer 1', 'role 1')", (O,)).fetchall()
    assert m == [("unknown",)]
    # reporting surface stays empty until evidence exists
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0


def test_rehearsal_submitted_cannot_be_silently_downgraded_even_by_privileged_role(conn):
    b, ids = seed(conn)
    as_owner(conn)
    conn.execute("select public.record_prior_submission(%s, date '2026-10-01', null, 'submitted via portal; confirmation email kept')", (ids["APP-001"],))
    as_admin(conn)
    for sql in ("update public.prior_opportunities set submission_state='unknown' where id=%s",
                "update public.prior_opportunities set attestation_text=null where id=%s",
                "update public.prior_opportunities set submitted_on=null where id=%s",
                "update public.prior_opportunities set import_batch_id=null where id=%s"):
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE"):
            with conn.transaction():
                conn.execute(sql, (ids["APP-001"],))
    as_owner(conn)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="STATE_CONFLICT"):
        with conn.transaction():
            conn.execute("select public.set_prior_not_submitted(%s, 'oops')", (ids["APP-001"],))
    assert conn.execute("select submission_state from public.prior_opportunities where id=%s", (ids["APP-001"],)).fetchone()[0] == "submitted"


def test_rehearsal_cross_owner_access_is_denied(conn):
    as_admin(conn)
    conn.execute("insert into auth.users(id,email) values (%s,'b@example.test') on conflict do nothing", (B_OWNER,))
    # app_owner is a singleton: B is an authenticated user who is NOT the owner (the only kind of "other user" this system can have)
    b, ids = seed(conn)
    bdoc = conn.execute("insert into public.candidate_documents(owner_id, bucket_id, storage_key, kind, content_type, status, uploaded_at)"
                        " values (%s,'application-receipts',%s,'application_receipt','image/png','uploaded',now()) returning id",
                        (B_OWNER, f"{B_OWNER}/{uuid.uuid4()}.png")).fetchone()[0]
    # RLS: B sees none of A's rows
    conn.execute("set local role authenticated"); conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(B_OWNER),))
    assert conn.execute("select count(*) from public.prior_opportunities").fetchone()[0] == 0
    assert conn.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):  # every write function starts with require_owner()
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, null, 'I am not the owner of this row')", (ids["APP-001"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):  # B cannot query A's history through the match function
        with conn.transaction():
            conn.execute("select * from public.prior_application_match(%s, null, null, 'beta', 'product manager intern')", (O,))
    # cross-owner document reference: A's row may not point at B's receipt (function check + FK)
    as_owner(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="uploaded application_receipt"):
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, %s, null)", (ids["APP-001"], bdoc))
    as_admin(conn)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with conn.transaction():
            conn.execute("update public.prior_opportunities set cv_document_id=%s where id=%s", (bdoc, ids["APP-002"]))


def test_rehearsal_invalid_receipt_and_document_references_are_rejected(conn):
    b, ids = seed(conn)
    as_owner(conn)
    pending = conn.execute("select document_id from public.register_candidate_document('application_receipt','image/png',500,'portal screenshot')").fetchone()[0]
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="uploaded application_receipt"):  # pending, not uploaded
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, %s, null)", (ids["APP-001"], pending))
    with pytest.raises(psycopg.errors.InvalidParameterValue):  # non-existent id
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, %s, null)", (ids["APP-001"], uuid.uuid4()))
    cv = conn.execute("select document_id from public.register_candidate_document('original_cv','application/pdf',500,'master')").fetchone()[0]
    conn.execute("select public.mark_candidate_document_uploaded(%s, %s)", (cv, h("cv-bytes")))
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="uploaded application_receipt"):  # a CV is not a receipt
        with conn.transaction():
            conn.execute("select public.record_prior_submission(%s, current_date, %s, null)", (ids["APP-001"], cv))
    conn.execute("select public.mark_candidate_document_uploaded(%s, %s)", (pending, h("png-bytes")))
    conn.execute("select public.record_prior_submission(%s, date '2026-10-02', %s, null)", (ids["APP-001"], pending))
    assert conn.execute("select evidence_class from public.confirmed_prior_applications where id=%s", (ids["APP-001"],)).fetchone()[0] == "T1"
    # CV link accepts only uploaded original_cv / prior_tailored_cv
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="cv document"):
        with conn.transaction():
            conn.execute("select public.link_prior_opportunity(%s, null, null, null, null, %s)", (ids["APP-002"], pending))
    conn.execute("select public.link_prior_opportunity(%s, null, null, null, null, %s)", (ids["APP-002"], cv))
    assert conn.execute("select cv_document_id from public.prior_opportunities where id=%s", (ids["APP-002"],)).fetchone()[0] == cv


def test_rehearsal_rollback_removes_batch_with_events_but_events_stay_append_only_otherwise(conn):
    b, n = simulate_import(conn, O, "pkg-roll")
    as_admin(conn)
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE_ROW"):  # no one deletes history directly
        with conn.transaction():
            conn.execute("delete from public.prior_opportunity_events where owner_id=%s", (O,))
    as_owner(conn)
    assert conn.execute("select public.rollback_candidate_import(%s)", (b,)).fetchone()[0] == {"facts": 0, "opportunities": 46}
    assert conn.execute("select count(*) from public.prior_opportunity_events where owner_id=%s", (O,)).fetchone()[0] == 0
    assert conn.execute("select current_setting('internpilot.batch_rollback', true)").fetchone()[0] in (None, "", "off")  # flag closed before the function returned
    # a session that sets the flag itself cannot delete protected events: the flag must name an applied batch that owns the event
    b2, _ = simulate_import(conn, O, "pkg-roll-2")
    as_admin(conn)
    for bad in ("on", str(uuid.uuid4()), str(b)):  # literal, random uuid, rolled-back batch
        conn.execute("select set_config('internpilot.batch_rollback', %s, true)", (bad,))
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="IMMUTABLE_ROW"):
            with conn.transaction():
                conn.execute("delete from public.prior_opportunity_events where owner_id=%s", (O,))
    conn.execute("select set_config('internpilot.batch_rollback', '', true)")
    assert conn.execute("select count(*) from public.prior_opportunity_events where owner_id=%s", (O,)).fetchone()[0] == 46
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="batch is rolled_back"):
        with conn.transaction():
            conn.execute("select public.rollback_candidate_import(%s)", (b,))


def test_rehearsal_existing_p1_p2_workflows_still_function(conn):
    as_owner(conn)
    # P2: sources and queue
    sid = conn.execute("select public.upsert_job_source('fixture','synthetic-board', false, '{}'::jsonb)").fetchone()[0]
    wid = conn.execute("select public.enqueue_work_item('scan_manual', '{}'::jsonb, 'scan_manual:test:1')").fetchone()[0]
    assert sid and wid
    # P1: profile, facts via the browser path (provenance columns only), verification, documents
    pid = conn.execute("select public.create_profile_version('{\"tracks\": [\"AI Product\"]}'::jsonb)").fetchone()[0]
    fid = conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'experience','Led growth team','cv:experience:1') returning id", (O, pid)).fetchone()[0]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # browser cannot set trust on insert
        with conn.transaction():
            conn.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, trust) values (%s,%s,'skill','x','cv','owner_attested')", (O, pid))
    assert conn.execute("select trust, verified_by_owner from public.evidence_facts where id=%s", (fid,)).fetchone() == ("unverified", False)
    conn.execute("update public.evidence_facts set claim='Led a growth team of 6' where id=%s", (fid,))  # unverified facts editable as before
    doc = conn.execute("select document_id from public.register_candidate_document('original_cv','application/pdf',1000,'master CV')").fetchone()[0]
    conn.execute("select public.mark_candidate_document_uploaded(%s,%s)", (doc, h("bytes")))
    conn.execute("select public.link_fact_document(%s,%s)", (fid, doc))
    conn.execute("select public.verify_fact(%s, true)", (fid,))
    assert conn.execute("select trust, verified_by_owner from public.evidence_facts where id=%s", (fid,)).fetchone() == ("document_backed", True)
    assert conn.execute("update public.evidence_facts set claim='changed' where id=%s", (fid,)).rowcount == 0  # verified facts stay locked
    conn.execute("select public.set_profile_eligibility('unknown','unknown', null, null, false, null)")
    # P2 jobs table untouched by the proposal
    as_admin(conn)
    conn.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url) values (%s,%s,'x1','fixture:synthetic-board:x1','Synthetic Co','Intern','https://example.test/x1')", (O, sid))
    assert conn.execute("select count(*) from public.jobs where owner_id=%s", (O,)).fetchone()[0] == 1


def test_match_function_rejects_sessions_without_identity_unless_service_context(conn):
    b, ids = seed(conn)
    # authenticated role with no subject (malformed/anonymous session) → rejected, not treated as a worker
    conn.execute("set local role authenticated"); conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute("select set_config('request.jwt.claim.role', 'authenticated', true)")  # as PostgREST would
    assert conn.execute("select public.is_service_context()").fetchone()[0] is False
    with pytest.raises(psycopg.errors.InvalidAuthorizationSpecification, match="UNAUTHENTICATED"):
        with conn.transaction():
            conn.execute("select * from public.prior_application_match(%s, null, null, 'beta', 'product manager intern')", (O,))
    # a non-owner authenticated user querying their own (empty) history is still refused: single-owner system
    conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(B_OWNER),))
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_OWNER"):
        with conn.transaction():
            conn.execute("select * from public.prior_application_match(%s, null, null, 'beta', 'product manager intern')", (B_OWNER,))
    # an anon API request is never a service context either
    conn.execute("select set_config('request.jwt.claim.sub', '', true)")
    conn.execute("select set_config('request.jwt.claim.role', 'anon', true)")
    assert conn.execute("select public.is_service_context()").fetchone()[0] is False
    # service_role API request → service context
    conn.execute("select set_config('request.jwt.claim.role', 'service_role', true)")
    assert conn.execute("select public.is_service_context()").fetchone()[0] is True
    # direct DB connection (worker/validator: no JWT claims, RLS-bypassing session role) → service context
    as_admin(conn); conn.execute("select set_config('request.jwt.claim.sub', '', true)"); conn.execute("select set_config('request.jwt.claim.role', '', true)")
    assert conn.execute("select public.is_service_context()").fetchone()[0] is True
    assert conn.execute("select count(*) from public.prior_application_match(%s, null, null, 'beta', 'product manager intern')", (O,)).fetchone()[0] == 1


def test_security_definer_functions_have_safe_search_path_and_no_public_execute(conn):
    rows = conn.execute("""
        select p.proname, p.prosecdef, coalesce(array_to_string(p.proconfig, ','), '') as cfg,
               has_function_privilege('anon', p.oid, 'execute') as anon_exec,
               has_function_privilege('authenticated', p.oid, 'execute') as auth_exec
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public' and p.proname in ('verify_fact','link_fact_document','register_candidate_document','record_prior_submission',
              'set_prior_progress','set_prior_not_submitted','link_prior_opportunity','prior_application_match','rollback_candidate_import','is_service_context')
        order by 1""").fetchall()
    assert len(rows) == 10
    for name, secdef, cfg, anon_exec, auth_exec in rows:
        assert secdef, name
        assert "search_path=public, pg_temp" in cfg, (name, cfg)
        assert not anon_exec, name
    # browser roles hold no write privilege on history tables; service_role does (it is the worker/import identity)
    for t in ("prior_opportunities", "prior_opportunity_events", "import_batches"):
        for role in ("authenticated", "anon"):
            for priv in ("INSERT", "UPDATE", "DELETE"):
                assert not conn.execute("select has_table_privilege(%s, %s, %s)", (role, f"public.{t}", priv)).fetchone()[0], (role, t, priv)
    for t in ("prior_opportunities", "prior_opportunity_events", "import_batches", "confirmed_prior_applications"):
        assert not conn.execute("select has_table_privilege('anon', %s, 'SELECT')", (f"public.{t}",)).fetchone()[0], t
        assert conn.execute("select has_table_privilege('authenticated', %s, 'SELECT')", (f"public.{t}",)).fetchone()[0], t
        for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
            assert not conn.execute("select has_table_privilege('authenticated', %s, %s)", (f"public.{t}", priv)).fetchone()[0], (t, priv)
    for fn in ("public.prior_opportunities_guard()", "public.prior_opportunity_events_guard()"):
        assert not conn.execute("select has_function_privilege('authenticated', %s, 'execute')", (fn,)).fetchone()[0], fn
    assert not conn.execute("select has_column_privilege('authenticated', 'public.evidence_facts', 'trust', 'INSERT')").fetchone()[0]
    assert conn.execute("select has_column_privilege('authenticated', 'public.evidence_facts', 'claim', 'INSERT')").fetchone()[0]


def _catalog(c) -> dict:
    q = {
        "rel": "select c.relkind::text||' '||c.relname from pg_class c where c.relnamespace='public'::regnamespace and c.relkind in ('r','v','i')",
        "col": "select table_name::text||'.'||column_name::text||' '||data_type::text from information_schema.columns where table_schema='public'",
        "con": "select conrelid::regclass::text||' '||conname||' '||pg_get_constraintdef(oid) from pg_constraint where connamespace='public'::regnamespace",
        "fn": "select p.proname||'('||pg_get_function_identity_arguments(p.oid)||')'||md5(p.prosrc) from pg_proc p where p.pronamespace='public'::regnamespace",
        "trg": "select tgrelid::regclass::text||' '||tgname from pg_trigger where not tgisinternal and tgrelid in (select oid from pg_class where relnamespace='public'::regnamespace)",
        "pol": "select schemaname||'.'||tablename||' '||policyname||' '||coalesce(qual,'')||' '||coalesce(with_check,'') from pg_policies where schemaname in ('public','storage')",
        "grant": "select table_name::text||' '||grantee::text||' '||privilege_type::text from information_schema.role_table_grants where table_schema='public' and grantee in ('anon','authenticated','service_role')",
    }
    return {k: set(r[0] for r in c.execute(v).fetchall()) for k, v in q.items()}


def test_emergency_rollback_script_restores_the_002_003_catalog_exactly(pg_dsn):
    """Apply 004 then the compensating script on a fresh transaction; the catalogue must equal the pre-004 state."""
    rollback_sql = (REPO / "db" / "proposals" / "004_rollback.proposed.sql").read_text()
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        before = _catalog(c)
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(PROPOSAL.read_text())  # harness without 004: forward then compensate
            assert _catalog(c) != before
            c.execute(rollback_sql)
        elif c.execute("select to_regclass('public.evidence_fact_reviews') is not null").fetchone()[0]:
            # harness at 005 (today's state): 004 can no longer be rolled back on its own — the 005 trigger depends on
            # evidence_facts.evidence_document_id. The compensating script must FAIL closed and leave the catalogue intact.
            with pytest.raises(psycopg.errors.DependentObjectsStillExist):
                with c.transaction():
                    c.execute(rollback_sql)
            after = _catalog(c)
            for k in before:
                assert after[k] == before[k], (k, sorted(after[k] ^ before[k])[:5])
            c.rollback()
            return
        else:
            c.execute(rollback_sql)  # harness already at 004: compensate then re-apply (round trip must be exact)
            assert _catalog(c) != before
            c.execute(PROPOSAL.read_text())
        after = _catalog(c)
        for k in before:
            assert after[k] == before[k], (k, sorted(after[k] ^ before[k])[:5])
        c.rollback()


def test_emergency_rollback_refuses_when_004_objects_hold_data(conn):
    simulate_import(conn, O, "pkg-keep")
    with pytest.raises(psycopg.errors.RaiseException, match="REFUSED"):
        with conn.transaction():
            conn.execute((REPO / "db" / "proposals" / "004_rollback.proposed.sql").read_text())
    assert conn.execute("select count(*) from public.prior_opportunities where owner_id=%s", (O,)).fetchone()[0] == 46


def test_validator_post_validate_004_runs_end_to_end_on_a_migrated_database(pg_dsn):
    """The hosted post-validation must execute every check without raising (the first hosted run crashed mid-way)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("p2v_post", REPO / "scripts" / "p2_hosted_validate.py")
    v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
    v.RESULTS.clear(); v.LINES.clear()
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id,email) values (%s,'h@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        pre = v.baseline_counts(c, O)
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(PROPOSAL.read_text())
        c.execute("create schema if not exists supabase_migrations")  # the CLI's bookkeeping table (not in the stub)
        c.execute("create table if not exists supabase_migrations.schema_migrations(version text primary key, name text, statements text[])")
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s, '001'), (%s, '002'), (%s, '003'), (%s, '004_p3_candidate_history')",
                  (v.MIG["001"], v.MIG["002"], v.MIG["003"], v.MIG["004"]))
        v.post_validate_004(c, O, pre)
        c.rollback()
    names = [n for n, ok, _ in v.RESULTS]
    assert len(names) == 13, names
    assert [n for n, ok, _ in v.RESULTS if not ok] == []


def test_flow_6b_linking_contract_https_only_single_event_and_states_preserved(conn):
    """Local coverage of the UAT Flow 6b positive path (hosted step BLOCKED 2026-10-28: no verified source URL exists):
    http:// is refused by the function itself (not only by the web schema) with no row, event or audit change; a valid
    https URL-only link writes exactly one identity_linked event and one prior_opportunity_linked audit row, keeps
    research_stage / submission_state / progress_state untouched and never marks anything submitted."""
    b, ids = seed(conn)
    as_owner(conn)
    oid = ids["APP-001"]  # the seeded cv_drafted row
    snap = lambda: conn.execute(  # noqa: E731
        "select (select md5(string_agg(o::text, ',' order by id)) from public.prior_opportunities o where owner_id=%s),"
        " (select count(*) from public.prior_opportunity_events where owner_id=%s),"
        " (select count(*) from public.audit_events where owner_id=%s)", (O, O, O)).fetchone()
    before = snap()
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="posting_url must be https"):
        with conn.transaction():
            conn.execute("select public.link_prior_opportunity(%s, 'http://example.com/job', null, null, null)", (oid,))
    assert snap() == before  # refusal: nothing written
    conn.execute("select public.link_prior_opportunity(%s, 'https://jobs.example/acme/pm-intern?ref=1', null, null, null)", (oid,))
    row = conn.execute("select posting_url, posting_url_normalized, research_stage, submission_state, progress_state, submitted_on from public.prior_opportunities where id=%s", (oid,)).fetchone()
    assert row == ("https://jobs.example/acme/pm-intern?ref=1", "https://jobs.example/acme/pm-intern", "cv_drafted", "unknown", "none", None)
    after = snap()
    assert after[1] == before[1] + 1 and after[2] == before[2] + 1
    ev = conn.execute("select event_type, to_state, note from public.prior_opportunity_events where opportunity_id=%s order by id desc limit 1", (oid,)).fetchone()
    assert ev == ("identity_linked", None, "identity linked")
    au = conn.execute("select actor, event_type, entity_id, metadata from public.audit_events where owner_id=%s order by id desc limit 1", (O,)).fetchone()
    assert au[0] == "owner" and au[1] == "prior_opportunity_linked" and au[2] == oid and au[3] == {"has_url": True, "has_key": False, "job_id": None}
    assert conn.execute("select count(*) from public.confirmed_prior_applications where owner_id=%s", (O,)).fetchone()[0] == 0
    # the other rows are untouched
    assert conn.execute("select count(*) from public.prior_opportunities where owner_id=%s and posting_url is not null", (O,)).fetchone()[0] == 1
