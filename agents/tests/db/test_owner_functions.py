from conftest import expect_error
from test_gaps_closed import H, approve, seed

from internpilot.privileges import grant_model


def test_profile_versions_and_eligibility_attestation(actors):
    c = actors.conn
    actors.as_user(actors.A)
    p1 = c.execute(
        'select public.create_profile_version(\'{"tracks":["AI Product"]}\'::jsonb)'
    ).fetchone()[0]
    expect_error(
        c,
        "select public.set_profile_eligibility('owner_confirmed','unknown',null,null,false,null)",
        contains="ATTESTATION_REQUIRED",
    )
    expect_error(
        c,
        "select public.set_profile_eligibility('owner_confirmed','unknown',null,null,true,'short')",
        contains="ATTESTATION_REQUIRED",
    )
    expect_error(
        c,
        "select public.set_profile_eligibility('maybe','unknown',null,null,true,'x')",
        contains="VALIDATION",
    )
    c.execute(
        "select public.set_profile_eligibility('owner_confirmed','needs_review','2027-01-04','2027-06-30',true,'I confirm I hold the right to work for this internship.')"
    )
    p2 = c.execute(
        'select public.create_profile_version(\'{"tracks":["Growth"]}\'::jsonb)'
    ).fetchone()[0]
    rows = c.execute(
        "select profile_version, work_auth_status, availability_start::text from public.candidate_profiles order by profile_version"
    ).fetchall()
    assert rows == [(1, "owner_confirmed", "2027-01-04"), (2, "owner_confirmed", "2027-01-04")], (
        "eligibility carried into new version"
    )
    assert p1 != p2
    events = [
        r[0] for r in c.execute("select event_type from public.audit_events order by id").fetchall()
    ]
    assert events == [
        "profile_version_created",
        "profile_eligibility_set",
        "profile_version_created",
    ]
    meta = c.execute(
        "select metadata from public.audit_events where event_type='profile_eligibility_set'"
    ).fetchone()[0]
    assert meta["attested"] is True and meta["work_auth_status"] == "owner_confirmed"


def test_verify_fact_audits_and_requires_source(actors):
    c = actors.conn
    actors.as_user(actors.A)
    pid = c.execute("select public.create_profile_version('{}'::jsonb)").fetchone()[0]
    fid = c.execute(
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'experience','Led growth team of 6','cv:experience:1') returning id",
        (actors.A, pid),
    ).fetchone()[0]
    c.execute("select public.verify_fact(%s, true)", (fid,))
    assert c.execute(
        "select verified_by_owner, verified_at is not null from public.evidence_facts where id=%s",
        (fid,),
    ).fetchone() == (True, True)
    # once verified, the browser cannot edit the claim text any more (policy using verified_by_owner=false)
    assert (
        c.execute("update public.evidence_facts set claim='changed' where id=%s", (fid,)).rowcount
        == 0
    )
    c.execute("select public.verify_fact(%s, false)", (fid,))
    assert c.execute(
        "select verified_by_owner, verified_at from public.evidence_facts where id=%s", (fid,)
    ).fetchone() == (False, None)
    meta = c.execute(
        "select metadata from public.audit_events where event_type='fact_verified'"
    ).fetchone()[0]
    assert "claim" not in meta and len(meta["claim_sha256"]) == 64, (
        "audit metadata holds a hash, not the claim text"
    )
    actors.as_user(actors.B)
    expect_error(c, "select public.verify_fact(%s, true)", (fid,), contains="NOT_OWNER")


def test_job_source_validation(actors):
    c = actors.conn
    actors.as_user(actors.A)
    expect_error(
        c,
        "select public.upsert_job_source('gmail_alert','x',true,'{}'::jsonb)",
        contains="VALIDATION",
    )
    expect_error(
        c,
        "select public.upsert_job_source('lever','Bad Token!',true,'{}'::jsonb)",
        contains="VALIDATION",
    )
    sid = c.execute(
        "select public.upsert_job_source('greenhouse','examplecorp',true,'{}'::jsonb)"
    ).fetchone()[0]
    assert (
        c.execute("select enabled from public.job_sources where id=%s", (sid,)).fetchone()[0]
        is True
    )
    expect_error(
        c,
        "insert into public.job_sources(owner_id, provider, site_token, enabled) values (%s,'lever','ok-token',true)",
        (actors.A,),
        # legacy grants: the insert policy refuses an enabled source; 2026 defaults or proposal 009: no INSERT privilege
        contains="row-level security" if grant_model(c) == "legacy" else "permission denied for table job_sources",
    )


def test_candidate_document_registration(actors):
    c = actors.conn
    actors.as_user(actors.A)
    expect_error(
        c,
        "select * from public.register_candidate_document('original_cv','text/plain',10,'x')",
        contains="VALIDATION",
    )
    expect_error(
        c,
        "select * from public.register_candidate_document('original_cv','application/pdf',20000000,'x')",
        contains="VALIDATION",
    )
    did, key = c.execute(
        "select * from public.register_candidate_document('original_cv','application/pdf',1234,'My CV v3')"
    ).fetchone()
    assert key == f"{actors.A}/{did}.pdf"
    c.execute("select public.mark_candidate_document_uploaded(%s, %s)", (did, H("9")))
    expect_error(
        c,
        "select public.mark_candidate_document_uploaded(%s, %s)",
        (did, H("9")),
        contains="NOT_FOUND_OR_NOT_PENDING",
    )
    actors.as_user(actors.B)
    assert c.execute("select count(*) from public.candidate_documents").fetchone()[0] == 0


def test_approve_happy_path_and_refusals(actors):
    s = seed(actors)
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="UNAUTHENTICATED",
    )
    actors.as_user(actors.A)
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',false,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="EXPLICIT_CONFIRM_REQUIRED",
    )
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',true,'I approve this exact package.')",
        (s["pkid"], H("f"), H("a"), H("b")),
        contains="HASH_MISMATCH",
    )
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,2,'assisted',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="STALE_VERSION",
    )
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,1,'permitted_browser',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="UNAUTHORIZED_CHANNEL",
    )
    actors.as_user(actors.B)
    expect_error(
        actors.conn,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="NOT_OWNER",
    )
    res = approve(actors, s)
    c = actors.conn
    assert (
        actors.peek("select status from public.application_packages where id=%s", (s["pkid"],))[0]
        == "approved"
    )
    assert actors.peek(
        "select state, approval_id::text, execution_mode from public.applications where id=%s",
        (s["aid"],),
    ) == ("approved", res["approval_id"], "assisted")
    assert actors.peek(
        "select decision, package_sha256, cv_sha256, answers_sha256, execution_mode, package_version from public.approvals where id=%s",
        (res["approval_id"],),
    ) == ("approved", s["pkg_hash"], H("a"), H("b"), "assisted", 1)
    # second approval of same package refused; no execute_application work item was created
    expect_error(
        c,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="STATE_CONFLICT",
    )
    assert (
        c.execute(
            "select count(*) from public.work_items where kind='execute_application'"
        ).fetchone()[0]
        == 0
    )


def test_reject_and_revision(actors):
    s = seed(actors)
    c = actors.conn
    actors.as_user(actors.A)
    res = c.execute(
        "select public.request_package_revision(%s, 'Please emphasise fintech work.')", (s["pkid"],)
    ).fetchone()[0]
    assert res["next_version"] == 2
    assert (
        actors.peek("select status from public.application_packages where id=%s", (s["pkid"],))[0]
        == "revision_requested"
    )
    assert actors.peek(
        "select state, approval_id, package_id from public.applications where id=%s",
        (s["aid"],),
    ) == ("cv_ready", None, None)
    assert c.execute("select kind, payload->>'job_id' from public.work_items").fetchone() == (
        "tailor_package",
        str(s["jid"]),
    )
    # a revision-requested package can never be approved later (T13)
    expect_error(
        c,
        "select public.approve_package(%s,%s,%s,%s,1,'assisted',true,'I approve this exact package.')",
        (s["pkid"], s["pkg_hash"], H("a"), H("b")),
        contains="STATE_CONFLICT",
    )


def test_reject_terminal(actors):
    s = seed(actors)
    c = actors.conn
    actors.as_user(actors.A)
    c.execute("select public.reject_package(%s, 'Not a fit')", (s["pkid"],))
    assert (
        actors.peek("select status from public.application_packages where id=%s", (s["pkid"],))[0]
        == "rejected"
    )
    assert (
        actors.peek("select state from public.applications where id=%s", (s["aid"],))[0]
        == "rejected"
    )
    assert c.execute("select count(*) from public.work_items").fetchone()[0] == 0


def test_receipt_confirmation_requires_evidence(actors):
    s = seed(actors)
    approve(actors, s)
    c = actors.conn
    actors.as_superuser()
    c.execute("update public.applications set state='manual_handoff' where id=%s", (s["aid"],))
    actors.as_user(actors.A)
    expect_error(
        c,
        "select public.confirm_application_receipt(%s,'applied',null,null,null)",
        (s["aid"],),
        contains="EVIDENCE_REQUIRED",
    )
    expect_error(
        c,
        "select public.confirm_application_receipt(%s,'applied',null,'wrong/key.pdf',null)",
        (s["aid"],),
        contains="VALIDATION",
    )
    c.execute(
        "select public.confirm_application_receipt(%s,'needs_verification',null,null,'waiting for employer email')",
        (s["aid"],),
    )
    assert (
        actors.peek("select state from public.applications where id=%s", (s["aid"],))[0]
        == "needs_verification"
    )
    c.execute(
        "select public.confirm_application_receipt(%s,'applied','ACME-REF-123',null,null)",
        (s["aid"],),
    )
    assert actors.peek(
        "select state, confirmation_reference, confirmed_at is not null from public.applications where id=%s",
        (s["aid"],),
    ) == ("applied", "ACME-REF-123", True)


def test_log_owner_event_allowlist(actors):
    c = actors.conn
    actors.as_user(actors.A)
    c.execute(
        "select public.log_owner_event('document_downloaded','candidate_document', gen_random_uuid(), '{\"ttl_seconds\":60}'::jsonb)"
    )
    expect_error(
        c,
        "select public.log_owner_event('package_approved','application_package', gen_random_uuid(), '{}'::jsonb)",
        contains="VALIDATION",
    )
    actors.as_user(actors.B)
    expect_error(
        c,
        "select public.log_owner_event('document_downloaded','candidate_document', gen_random_uuid(), '{}'::jsonb)",
        contains="NOT_OWNER",
    )
