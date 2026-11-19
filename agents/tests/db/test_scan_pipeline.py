"""T03 idempotent scans, T25 failures never close jobs, staleness, cross-source dedupe, policy gating, scheduler keys."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from internpilot.config import Settings
from internpilot.net import SafeHttpClient
from internpilot.scan import STALE_AFTER_MISSES, run_scan
from internpilot.scheduler import daily_key, priority_key, tick

A = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
NOW = datetime(2026, 10, 25, 0, 0, tzinfo=UTC)


def seed(conn, sources):
    conn.execute("insert into auth.users(id,email) values (%s,'a@example.test')", (A,))
    conn.execute("insert into public.app_owner(owner_id) values (%s)", (A,))
    ids = []
    for provider, token, config in sources:
        ids.append(
            conn.execute(
                "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,%s,%s,true,%s::jsonb) returning id",
                (A, provider, token, __import__("json").dumps(config)),
            ).fetchone()[0]
        )
    return ids


def settings(**kw):
    return Settings(**kw)


def noclient():
    return SafeHttpClient(
        allowlist=frozenset(),
        transport=lambda *a: (_ for _ in ()).throw(AssertionError("network must not be used")),
    )


def jobs(conn):
    return conn.execute(
        "select external_job_id, status, consecutive_misses from public.jobs where owner_id=%s order by external_job_id",
        (A,),
    ).fetchall()


def test_T03_hundred_repeated_scans_produce_no_duplicates(db):
    seed(db, [("fixture", "synthetic-board", {})])
    first = run_scan(db, settings(), A, "scan_manual", "k0", client=noclient(), now=NOW)
    assert first.status == "success" and first.sources[0].inserted == 12
    for i in range(1, 100):
        s = run_scan(
            db,
            settings(),
            A,
            "scan_manual",
            f"k{i}",
            client=noclient(),
            now=NOW + timedelta(minutes=i),
        )
        assert s.status == "success" and s.sources[0].inserted == 0 and s.sources[0].updated == 12
    assert (
        db.execute("select count(*) from public.jobs where owner_id=%s", (A,)).fetchone()[0] == 12
    )
    assert (
        db.execute(
            "select count(*) from public.agent_runs where owner_id=%s and run_type='scan_manual'",
            (A,),
        ).fetchone()[0]
        == 100
    )
    assert all(r[1] == "open" and r[2] == 0 for r in jobs(db))


def test_run_is_idempotent_per_key(db):
    seed(db, [("fixture", "synthetic-board", {})])
    a = run_scan(db, settings(), A, "scan_daily", "same", client=noclient(), now=NOW)
    b = run_scan(db, settings(), A, "scan_daily", "same", client=noclient(), now=NOW)
    assert (
        a.run_id == b.run_id
        and b.reused
        and db.execute("select count(*) from public.agent_runs").fetchone()[0] == 1
    )


def test_T25_failed_source_leaves_others_working_and_jobs_intact(db):
    ok_id, _bad_id = seed(
        db, [("fixture", "good-board", {}), ("fixture", "bad-board", {"fail": "timeout"})]
    )
    s = run_scan(db, settings(), A, "scan_manual", "k1", client=noclient(), now=NOW)
    assert s.status == "partial"
    by = {x.site_token: x for x in s.sources}
    assert by["good-board"].status == "ok" and by["good-board"].inserted == 12
    assert by["bad-board"].status == "failed" and by["bad-board"].error_code == "SOURCE_TIMEOUT"
    # make the good source fail next time: nothing may be closed/staled or deleted
    db.execute(
        'update public.job_sources set config=\'{"fail":"429"}\'::jsonb where id=%s', (ok_id,)
    )
    for i in range(5):
        s = run_scan(
            db,
            settings(),
            A,
            "scan_manual",
            f"f{i}",
            client=noclient(),
            now=NOW + timedelta(hours=i + 1),
        )
        assert s.status == "failed"
    assert all(r[1] == "open" and r[2] == 0 for r in jobs(db)), (
        "failed scans never touch job status or miss counters"
    )
    src = db.execute(
        "select last_status, last_error from public.job_sources where id=%s", (ok_id,)
    ).fetchone()
    assert src[0] == "blocked" and src[1].startswith("RATE_LIMITED")


def test_stale_only_after_three_successful_misses(db):
    (sid,) = seed(db, [("fixture", "synthetic-board", {})])
    run_scan(db, settings(), A, "scan_manual", "k0", client=noclient(), now=NOW)
    db.execute(
        'update public.job_sources set config=\'{"subset":["fixture-001","fixture-002"]}\'::jsonb where id=%s',
        (sid,),
    )
    for i in range(1, STALE_AFTER_MISSES + 1):
        s = run_scan(
            db,
            settings(),
            A,
            "scan_manual",
            f"k{i}",
            client=noclient(),
            now=NOW + timedelta(hours=i),
        )
        stale = db.execute("select count(*) from public.jobs where status='stale'").fetchone()[0]
        assert stale == (0 if i < STALE_AFTER_MISSES else 10), f"after {i} misses"
        assert s.sources[0].staled == (10 if i == STALE_AFTER_MISSES else 0)
    assert (
        db.execute("select count(*) from public.jobs where status='closed'").fetchone()[0] == 0
    ), "closed is never set by discovery"
    # the posting reappears: it is reopened, not duplicated
    db.execute("update public.job_sources set config='{}'::jsonb where id=%s", (sid,))
    run_scan(
        db, settings(), A, "scan_manual", "back", client=noclient(), now=NOW + timedelta(days=1)
    )
    assert (
        db.execute("select count(*) from public.jobs").fetchone()[0] == 12
        and db.execute("select count(*) from public.jobs where status='open'").fetchone()[0] == 12
    )


def test_same_posting_on_two_sources_is_not_duplicated(db):
    a, b = seed(db, [("fixture", "board-a", {}), ("fixture", "board-b", {})])
    db.execute("update public.jobs set canonical_key = canonical_key where false")
    s = run_scan(db, settings(), A, "scan_manual", "k", client=noclient(), now=NOW)
    # both fixture boards emit distinct canonical keys (token in key) → 24 rows; now force a collision
    assert db.execute("select count(*) from public.jobs").fetchone()[0] == 24
    db.execute(
        "update public.jobs set canonical_key='shared:1' where source_id=%s and external_job_id='fixture-001'",
        (a,),
    )
    db.execute("delete from public.jobs where source_id=%s and external_job_id='fixture-001'", (b,))
    db.execute(
        'update public.job_sources set config=\'{"subset":["fixture-001"]}\'::jsonb where id=%s',
        (b,),
    )
    db.execute("update public.jobs set canonical_key='fixture:board-b:fixture-001' where false")
    # make board-b's fixture-001 map to the shared key by renaming the existing a-row's key to what b will produce
    db.execute(
        "update public.jobs set canonical_key='fixture:board-b:fixture-001' where source_id=%s and external_job_id='fixture-001'",
        (a,),
    )
    s = run_scan(
        db, settings(), A, "scan_manual", "k2", client=noclient(), now=NOW + timedelta(hours=1)
    )
    by = {x.site_token: x for x in s.sources}
    assert by["board-b"].cross_source_duplicates == 1 and by["board-b"].inserted == 0
    assert (
        db.execute(
            "select count(*) from public.jobs where external_job_id='fixture-001'"
        ).fetchone()[0]
        == 1
    )


def test_live_providers_blocked_until_real_fetch_enabled(db):
    seed(db, [("greenhouse", "examplecorp", {}), ("lever", "examplesite", {})])
    s = run_scan(
        db, settings(ENABLE_REAL_JOB_FETCH=False), A, "scan_manual", "k", client=noclient(), now=NOW
    )
    assert s.status == "failed" and all(
        x.status == "blocked" and "ENABLE_REAL_JOB_FETCH" in (x.error_message or "")
        for x in s.sources
    )
    assert db.execute("select count(*) from public.jobs").fetchone()[0] == 0


@pytest.mark.parametrize("switches", [{"ENABLE_REAL_JOB_FETCH": True}, {"WORKER_MODE": "live_readonly"}])
def test_one_switch_alone_never_reads_a_real_board(db, switches):
    """P4.2: live reads need WORKER_MODE=live_readonly AND ENABLE_REAL_JOB_FETCH=true; noclient() fails on any request."""
    seed(db, [("greenhouse", "examplecorp", {}), ("lever", "examplesite", {})])
    s = run_scan(db, settings(**switches), A, "scan_manual", "k1", client=noclient(), now=NOW)
    assert s.status == "failed" and all(
        x.status == "blocked" and "WORKER_MODE=" in (x.error_message or "") and "ENABLE_REAL_JOB_FETCH=" in (x.error_message or "")
        for x in s.sources
    )
    assert db.execute("select count(*) from public.jobs").fetchone()[0] == 0
    rows = db.execute("select last_status, last_error from public.job_sources").fetchall()
    assert all(r[0] == "blocked" and "fixture-first" in r[1] for r in rows), (
        "a blocked source is reported, never shown as zero jobs"
    )


def test_submission_mode_integration(db):
    seed(db, [("fixture", "synthetic-board", {})])
    s = settings()
    assert s.SUBMISSION_MODE == "disabled" and s.DAILY_APPLICATION_LIMIT == 0
    run_scan(db, s, A, "scan_manual", "k", client=noclient(), now=NOW)
    assert (
        db.execute(
            "select count(*) from public.work_items where kind='execute_application'"
        ).fetchone()[0]
        == 0
    )
    assert db.execute("select count(*) from public.applications").fetchone()[0] == 0, (
        "discovery never creates applications"
    )


def test_scheduler_tick_is_idempotent(db):
    seed(db, [])
    db.execute("set local role postgres")
    assert tick(db, settings(), A, NOW) == ["scan_daily"]
    assert tick(db, settings(), A, NOW + timedelta(hours=5)) == []
    assert tick(db, settings(), A, NOW + timedelta(days=1)) == ["scan_daily"]
    assert tick(
        db, settings(ENABLE_PRIORITY_REFRESH=True), A, NOW + timedelta(days=1, hours=7)
    ) == ["scan_priority"]
    assert daily_key(A, NOW).endswith("2026-10-25") and priority_key(
        A, NOW + timedelta(hours=7)
    ).endswith(":1")
    kinds = sorted(r[0] for r in db.execute("select kind from public.work_items").fetchall())
    assert kinds == ["scan_daily", "scan_daily", "scan_priority"]
