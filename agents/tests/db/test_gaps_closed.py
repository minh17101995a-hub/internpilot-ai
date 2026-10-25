"""Every [EXPECT SUCCESS = GAP] probe from docs/evidence/P0_db_probes.sql must now FAIL."""

from conftest import expect_error

H = lambda ch: ch * 64


def seed(actors):
    """Owner A with an open job, a QA-passed resume, a package awaiting approval and the matching application (service path)."""
    c = actors.conn
    actors.as_superuser()
    A = actors.A
    pid = c.execute(
        "insert into public.candidate_profiles(owner_id, profile_version) values (%s,1) returning id",
        (A,),
    ).fetchone()[0]
    sid = c.execute(
        "insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture','synthetic') returning id",
        (A,),
    ).fetchone()[0]
    jid = c.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url, status) values (%s,%s,'fixture-001','fixture:example-001','Example Labs','AI Strategy Intern','https://example.org/careers/example-001','open') returning id",
        (A, sid),
    ).fetchone()[0]
    rid = c.execute(
        "insert into public.resume_versions(owner_id, job_id, profile_id, version, template_id, pdf_storage_key, cv_sha256, qa_status) values (%s,%s,%s,1,'ats-v1','tailored-resumes/opaque-1.pdf',%s,'passed') returning id",
        (A, jid, pid, H("a")),
    ).fetchone()[0]
    pkg_hash = c.execute(
        "select public.compute_package_sha256(%s,%s,%s,1,null)", (H("a"), H("b"), H("c"))
    ).fetchone()[0]
    pkid = c.execute(
        "insert into public.application_packages(owner_id, job_id, resume_version_id, answers, answers_sha256, package_sha256, job_snapshot_sha256, status, version) values (%s,%s,%s,'{\"q1\":\"yes\"}'::jsonb,%s,%s,%s,'awaiting_approval',1) returning id",
        (A, jid, rid, H("b"), pkg_hash, H("c")),
    ).fetchone()[0]
    aid = c.execute(
        "insert into public.applications(owner_id, job_id, package_id, state) values (%s,%s,%s,'awaiting_approval') returning id",
        (A, jid, pkid),
    ).fetchone()[0]
    return {
        "pid": pid,
        "sid": sid,
        "jid": jid,
        "rid": rid,
        "pkid": pkid,
        "aid": aid,
        "pkg_hash": pkg_hash,
    }


def approve(actors, s, **kw):
    actors.as_user(actors.A)
    args = {
        "p": s["pkid"],
        "ph": s["pkg_hash"],
        "cv": H("a"),
        "an": H("b"),
        "v": 1,
        "mode": "assisted",
        "ok": True,
        "txt": "I approve this exact package for this job.",
    }
    args.update(kw)
    return actors.conn.execute(
        "select public.approve_package(%(p)s,%(ph)s,%(cv)s,%(an)s,%(v)s,%(mode)s,%(ok)s,%(txt)s)",
        args,
    ).fetchone()[0]


def test_G_A1_approvals_immutable(actors):
    s = seed(actors)
    res = approve(actors, s)
    actors.as_superuser()
    expect_error(
        actors.conn,
        "update public.approvals set decision='rejected' where id=%s",
        (res["approval_id"],),
        contains="IMMUTABLE_ROW",
    )
    expect_error(
        actors.conn,
        "delete from public.approvals where id=%s",
        (res["approval_id"],),
        contains="IMMUTABLE_ROW",
    )
    actors.as_service()
    expect_error(
        actors.conn,
        "update public.approvals set decision='rejected' where id=%s",
        (res["approval_id"],),
    )


def test_G_L1_audit_immutable(actors):
    seed(actors)
    actors.as_superuser()
    actors.conn.execute(
        "insert into public.audit_events(owner_id, actor, event_type, entity_type) values (%s,'system','probe','probe')",
        (actors.A,),
    )
    expect_error(
        actors.conn,
        "update public.audit_events set event_type='tampered'",
        contains="IMMUTABLE_ROW",
    )
    expect_error(actors.conn, "delete from public.audit_events", contains="IMMUTABLE_ROW")


def test_G_A2_A3_approval_must_bind_to_awaiting_package_with_matching_hashes(actors):
    s = seed(actors)
    actors.as_superuser()
    A = actors.A
    base = "insert into public.approvals(owner_id, package_id, decision, package_sha256, answers_sha256, cv_sha256, job_snapshot_sha256, approved_by, explicit_consent, consent_text) values (%s,%s,'approved',%s,%s,%s,%s,%s,true,'consent text ok')"
    expect_error(
        actors.conn,
        base,
        (A, s["pkid"], H("f"), H("b"), H("a"), H("c"), A),
        contains="HASH_MISMATCH",
    )
    expect_error(
        actors.conn,
        base,
        (A, s["pkid"], s["pkg_hash"], H("f"), H("a"), H("c"), A),
        contains="HASH_MISMATCH",
    )
    actors.conn.execute(
        "update public.application_packages set status='rejected' where id=%s", (s["pkid"],)
    )
    expect_error(
        actors.conn,
        base,
        (A, s["pkid"], s["pkg_hash"], H("b"), H("a"), H("c"), A),
        contains="STATE_CONFLICT",
    )


def test_G_P1_package_frozen_after_awaiting(actors):
    s = seed(actors)
    actors.as_superuser()
    expect_error(
        actors.conn,
        "update public.application_packages set answers_sha256=%s where id=%s",
        (H("d"), s["pkid"]),
        contains="PACKAGE_FROZEN",
    )
    expect_error(
        actors.conn,
        "update public.application_packages set status='draft' where id=%s",
        (s["pkid"],),
        contains="INVALID_TRANSITION",
    )


def test_G_R1_hash_format_enforced(actors):
    s = seed(actors)
    actors.as_superuser()
    expect_error(
        actors.conn,
        "insert into public.resume_versions(owner_id, job_id, profile_id, version, template_id, pdf_storage_key, cv_sha256, qa_status) values (%s,%s,%s,2,'ats-v1','k','not-a-hash','passed')",
        (actors.A, s["jid"], s["pid"]),
        contains="resume_cv_sha256_format",
    )


def test_G_S1_S2_application_binding(actors):
    s = seed(actors)
    res = approve(actors, s)
    actors.as_superuser()
    A = actors.A
    # another job for a second application
    jid2 = actors.conn.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url, status) values (%s,%s,'fixture-002','fixture:example-002','E2','T2','https://example.org/2','open') returning id",
        (A, s["sid"]),
    ).fetchone()[0]
    expect_error(
        actors.conn,
        "insert into public.applications(owner_id, job_id, approval_id, state) values (%s,%s,%s,'approved')",
        (A, jid2, res["approval_id"]),
        contains="applications_approved_requires_package",
    )
    # approval of package X cannot bind an application whose package is Y (composite FK)
    pk2 = actors.conn.execute(
        "insert into public.application_packages(owner_id, job_id, resume_version_id, answers_sha256, package_sha256, status, version) values (%s,%s,%s,%s,%s,'draft',1) returning id",
        (A, jid2, s["rid"], H("b"), H("e")),
    ).fetchone()[0]
    expect_error(
        actors.conn,
        "insert into public.applications(owner_id, job_id, package_id, approval_id, state) values (%s,%s,%s,%s,'approved')",
        (A, jid2, pk2, res["approval_id"]),
        contains="APPROVAL_NOT_VALID_FOR_PACKAGE",
    )


def test_G_S3_transitions_guarded(actors):
    s = seed(actors)
    approve(actors, s)
    actors.as_superuser()
    expect_error(
        actors.conn,
        "update public.applications set state='needs_verification' where id=%s",
        (s["aid"],),
        contains="INVALID_TRANSITION",
    )
    expect_error(
        actors.conn,
        "update public.applications set state='applied' where id=%s",
        (s["aid"],),
        contains="INVALID_TRANSITION",
    )
    expect_error(
        actors.conn,
        "update public.applications set state='submitting' where id=%s",
        (s["aid"],),
        contains="SUBMITTING_REQUIRES_NEW_ATTEMPT_KEY",
    )
    actors.conn.execute(
        "update public.applications set state='submitting', attempt_key='att-1' where id=%s",
        (s["aid"],),
    )
    actors.conn.execute(
        "update public.applications set state='needs_verification' where id=%s", (s["aid"],)
    )
    expect_error(
        actors.conn,
        "update public.applications set state='approved' where id=%s",
        (s["aid"],),
        contains="INVALID_TRANSITION",
    )
    expect_error(
        actors.conn,
        "update public.applications set state='applied' where id=%s",
        (s["aid"],),
        contains="applications_check1",
    )


def test_G_S4_one_active_application_per_job(actors):
    s = seed(actors)
    actors.as_superuser()
    A = actors.A
    expect_error(
        actors.conn,
        "insert into public.applications(owner_id, job_id, state) values (%s,%s,'discovered')",
        (A, s["jid"]),
        contains="ux_applications_active_per_job",
    )
    actors.conn.execute("update public.applications set state='withdrawn' where id=%s", (s["aid"],))
    actors.conn.execute(
        "insert into public.applications(owner_id, job_id, state) values (%s,%s,'discovered')",
        (A, s["jid"]),
    )


def test_G_Q1_execute_application_cannot_be_enqueued(actors):
    s = seed(actors)
    actors.as_user(actors.A)
    expect_error(
        actors.conn,
        "select public.enqueue_work_item('execute_application','{}'::jsonb,'k1')",
        contains="KIND_NOT_ALLOWED_FROM_UI",
    )
    expect_error(
        actors.conn,
        "select public.enqueue_system_work(%s,'execute_application','{}'::jsonb,'k2')",
        (actors.A,),
        contains="permission denied",
    )
    wid = actors.conn.execute(
        "select public.enqueue_work_item('scan_manual','{}'::jsonb,'scan_manual:x')"
    ).fetchone()[0]
    assert (
        actors.conn.execute(
            "select public.enqueue_work_item('scan_manual','{}'::jsonb,'scan_manual:x')"
        ).fetchone()[0]
        == wid
    ), "idempotent"
    actors.as_service()
    expect_error(
        actors.conn,
        "select public.enqueue_system_work(%s,'execute_application','{}'::jsonb,'k3')",
        (actors.A,),
        contains="SUBMISSION_DISABLED",
    )
    actors.as_superuser()
    expect_error(
        actors.conn,
        'insert into public.work_items(owner_id, kind, idempotency_key, payload) values ({},\'execute_application\',\'k4\',\'{{"source_id":"{}","execution_mode":"assisted"}}\'::jsonb)'.format(
            "%s", s["sid"]
        ),
        (actors.A,),
        contains="SUBMISSION_DISABLED",
    )
