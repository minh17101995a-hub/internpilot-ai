from conftest import expect_error

from internpilot.privileges import grant_model


def test_owner_function_requires_jwt(actors):
    expect_error(
        actors.conn, "select public.create_profile_version('{}'::jsonb)", contains="UNAUTHENTICATED"
    )


def test_rls_isolation(actors):
    c = actors.conn
    actors.as_user(actors.A)
    pid = c.execute(
        'select public.create_profile_version(\'{"tracks":["AI Product"]}\'::jsonb)'
    ).fetchone()[0]
    c.execute(
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'skill','Built an agent','cv:projects')",
        (actors.A, pid),
    )
    assert c.execute("select count(*) from public.candidate_profiles").fetchone()[0] == 1
    assert c.execute("select count(*) from public.evidence_facts").fetchone()[0] == 1
    assert c.execute("select count(*) from public.audit_events").fetchone()[0] == 1
    actors.as_user(actors.B)
    assert c.execute("select count(*) from public.candidate_profiles").fetchone()[0] == 0
    assert c.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    assert c.execute("select count(*) from public.audit_events").fetchone()[0] == 0
    assert c.execute("select count(*) from public.app_owner").fetchone()[0] == 0
    # B is authenticated but not the owner: every owner function refuses
    expect_error(c, "select public.create_profile_version('{}'::jsonb)", contains="NOT_OWNER")
    expect_error(
        c,
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'skill','x','cv')",
        (actors.A, pid),
        contains="row-level security",
    )
    expect_error(
        c,
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'skill','x','cv')",
        (actors.B, pid),
        contains="row-level security",
    )
    actors.as_user(None)
    if grant_model(c) == "legacy":   # anon holds SELECT through the legacy default; RLS returns no row
        assert c.execute("select count(*) from public.candidate_profiles").fetchone()[0] == 0
    else:                            # 2026 defaults or proposal 009: anon holds no privilege at all
        expect_error(c, "select count(*) from public.candidate_profiles", contains="permission denied")


def test_browser_cannot_write_profiles_or_sensitive_columns_directly(actors):
    c = actors.conn
    actors.as_user(actors.A)
    pid = c.execute("select public.create_profile_version('{}'::jsonb)").fetchone()[0]
    expect_error(
        c,
        "insert into public.candidate_profiles(owner_id, profile_version) values (%s, 99)",
        (actors.A,),
        contains="permission denied",
    )
    expect_error(
        c,
        "update public.candidate_profiles set work_auth_status='owner_confirmed' where id=%s",
        (pid,),
        contains="permission denied",
    )
    sid = c.execute(
        "select public.upsert_job_source('lever','example-site',false,'{}'::jsonb)"
    ).fetchone()[0]
    expect_error(
        c,
        "update public.job_sources set enabled=true where id=%s",
        (sid,),
        contains="permission denied",
    )
    expect_error(
        c,
        "update public.job_sources set provider='gmail_alert' where id=%s",
        (sid,),
        contains="permission denied",
    )
    # config column is allowed (non-sensitive)
    c.execute('update public.job_sources set config=\'{"note":"ok"}\'::jsonb where id=%s', (sid,))
    # facts: cannot self-verify by direct update
    fid = c.execute(
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) values (%s,%s,'skill','x','cv:skills') returning id",
        (actors.A, pid),
    ).fetchone()[0]
    expect_error(
        c,
        "update public.evidence_facts set verified_by_owner=true, verified_at=now() where id=%s",
        (fid,),
        contains="permission denied",
    )
    expect_error(
        c,
        "insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref, verified_by_owner, verified_at) values (%s,%s,'skill','x','cv',true,now())",
        (actors.A, pid),
        contains="permission denied",  # since 004 the browser role holds column-level INSERT only (no verified_* columns)
    )


def test_browser_cannot_touch_privileged_tables(actors):
    c = actors.conn
    model = grant_model(c)
    actors.as_user(actors.A)
    for sql in (
        "insert into public.approvals(owner_id, package_id, decision, package_sha256, answers_sha256, cv_sha256, approved_by) values (%s, gen_random_uuid(), 'rejected', repeat('a',64), repeat('a',64), repeat('a',64), %s)",
        "insert into public.audit_events(owner_id, actor, event_type, entity_type) values (%s, 'owner', 'x', 'x')",
        "insert into public.work_items(owner_id, kind, idempotency_key) values (%s, 'scan_manual', 'k')",
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url) values (%s, gen_random_uuid(), 'x', 'x', 'E', 'T', 'https://e.org/x')",
    ):
        msg = expect_error(c, sql, (actors.A, actors.A) if sql.count("%s") == 2 else (actors.A,))
        if model == "legacy":   # broad default grants: row-level security (or the bind trigger) is what refuses
            assert "row-level security" in msg or "PACKAGE_NOT_FOUND" in msg, msg
        else:                   # 2026 defaults or proposal 009: the role holds no INSERT privilege at all
            assert "permission denied for table" in msg, msg
    if model == "legacy":
        assert c.execute("update public.applications set state='applied'").rowcount == 0   # RLS filters every row
    else:
        expect_error(c, "update public.applications set state='applied'", contains="permission denied")
    expect_error(c, "delete from public.audit_events", contains="permission denied")
