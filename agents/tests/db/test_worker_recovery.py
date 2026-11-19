"""Worker reliability after the interrupted live scan of 2026-10-26 (local PostgreSQL harness, real worker code).

Evidence that motivated these tests (checklists/evidence/p2_hosted_20261026.md): the validator killed the worker after
900 s (SIGKILL); the scan held one transaction, so nothing was committed; the work item stayed `leased` and the run
`running`; the lease (600 s) expired while the worker was still alive; and a later drain would have reused the stale
run key and marked the item `succeeded` without scanning.
"""

from __future__ import annotations

import signal
import time
import uuid

import psycopg
import pytest

from internpilot import db, worker
from internpilot.config import Settings
from internpilot.sources import REGISTRY, FixtureAdapter
from internpilot.worker import WorkerInterrupted, process_one

C = uuid.UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeee5")


def settings(dsn: str, worker: str = "w-test") -> Settings:
    return Settings(WORKER_ID=worker, SUPABASE_DATABASE_URL=dsn, WORKER_LEASE_SECONDS=600)


@pytest.fixture()
def owner(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into auth.users(id,email) values (%s,'e@example.test') on conflict do nothing",
            (C,),
        )
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (C,))
    yield C
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("delete from public.jobs where owner_id=%s", (C,))
        c.execute("delete from public.job_sources where owner_id=%s", (C,))
        c.execute("delete from public.work_items where owner_id=%s", (C,))
        c.execute("delete from public.agent_runs where owner_id=%s", (C,))
        c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
        c.execute("delete from public.audit_events where owner_id=%s", (C,))
        c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
        c.execute("delete from public.app_owner where owner_id=%s", (C,))


def add_fixture_sources(dsn: str, *tokens: str) -> list[uuid.UUID]:
    with psycopg.connect(dsn, autocommit=True) as c:
        return [
            c.execute(
                "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,'fixture',%s,true,'{}'::jsonb) returning id",
                (C, t),
            ).fetchone()[0]
            for t in tokens
        ]


def enqueue(dsn: str, key: str) -> uuid.UUID:
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute(
            "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)", (C, key)
        ).fetchone()[0]


def q(dsn: str, sql: str, *args):
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute(sql, args).fetchall()


class HookedFixture:
    """Real fixture adapter, with a hook before the n-th source is discovered (1-based)."""

    provider = "fixture"

    def __init__(self, hooks: dict[int, object]):
        self.hooks = hooks
        self.calls = 0
        self.inner = FixtureAdapter()

    def discover(self, source, client, now):
        self.calls += 1
        hook = self.hooks.get(self.calls)
        if hook is not None:
            hook()
        return self.inner.discover(source, client, now)


def test_redelivered_item_with_stale_running_run_is_never_reported_success(pg_dsn, owner):
    add_fixture_sources(pg_dsn, "board-a")
    wid = enqueue(pg_dsn, "scan_manual:recovery:1")
    # reproduce the hosted state: attempt 1 leased, lease expired, its run (legacy key) still running
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "update public.work_items set status='leased', leased_by='dead-worker', attempts=1, "
            "lease_expires_at=now() - interval '1 hour' where id=%s",
            (wid,),
        )
        c.execute(
            "insert into public.agent_runs(owner_id, run_type, status, idempotency_key) values (%s,'scan_manual','running',%s)",
            (C, f"run:{wid}"),
        )
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, settings(pg_dsn)) is True
    runs = dict(
        q(pg_dsn, "select idempotency_key, status from public.agent_runs where owner_id=%s", C)
    )
    assert runs[f"run:{wid}"] == "failed", "the interrupted attempt is closed truthfully"
    assert runs[f"run:{wid}:a2"] == "success", "the retry is a new, real run"
    err = q(pg_dsn, "select errors from public.agent_runs where idempotency_key=%s", f"run:{wid}")[
        0
    ][0]
    assert err[-1]["code"] == "INTERRUPTED"
    assert q(pg_dsn, "select status from public.work_items where id=%s", wid)[0][0] == "succeeded"
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 12


def test_progress_is_committed_per_source_and_visible_mid_run(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a", "board-b")
    wid = enqueue(pg_dsn, "scan_manual:recovery:2")
    seen: dict[str, object] = {}

    def check_from_outside():
        seen["jobs"] = q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0]
        seen["sources_done"] = q(
            pg_dsn,
            "select (select count(*) from jsonb_object_keys(source_summary)) from public.agent_runs where idempotency_key=%s",
            f"run:{wid}:a1",
        )[0][0]
        seen["lease_left"] = q(
            pg_dsn,
            "select extract(epoch from lease_expires_at - now()) from public.work_items where id=%s",
            wid,
        )[0][0]

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({2: check_from_outside}))
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, settings(pg_dsn)) is True
    assert seen["jobs"] == 12, "source 1 is durable before source 2 starts"
    assert seen["sources_done"] == 1
    assert float(seen["lease_left"]) > 590, "lease extended after each source"
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 24


def test_interruption_marks_run_failed_and_item_dead_without_retry(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a", "board-b")
    wid = enqueue(pg_dsn, "scan_manual:recovery:3")

    def sigterm():
        raise WorkerInterrupted("received signal 15")

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({2: sigterm}))
    with db.connect(pg_dsn) as conn, pytest.raises(WorkerInterrupted):
        process_one(conn, settings(pg_dsn))
    status, last_error = q(
        pg_dsn, "select status, last_error from public.work_items where id=%s", wid
    )[0]
    assert status == "dead" and last_error.startswith("INTERRUPTED")
    run_status, errors = q(
        pg_dsn,
        "select status, errors from public.agent_runs where idempotency_key=%s",
        f"run:{wid}:a1",
    )[0]
    assert run_status == "failed" and errors[-1]["code"] == "INTERRUPTED"
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 12, (
        "completed source kept"
    )
    assert (
        q(
            pg_dsn,
            "select count(*) from public.audit_events where owner_id=%s and event_type='work_item_interrupted'",
            C,
        )[0][0]
        == 1
    )
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, settings(pg_dsn)) is False, (
            "an interrupted scan is not re-run implicitly"
        )


def test_lost_lease_stops_without_completing_or_failing_the_item(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a", "board-b")
    wid = enqueue(pg_dsn, "scan_manual:recovery:4")

    def takeover():
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            c.execute("update public.work_items set leased_by='other-worker' where id=%s", (wid,))

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({1: takeover}))
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, settings(pg_dsn)) is True
    status, leased_by = q(
        pg_dsn, "select status, leased_by from public.work_items where id=%s", wid
    )[0]
    assert (status, leased_by) == ("leased", "other-worker"), "the new owner's state is untouched"
    assert (
        q(pg_dsn, "select status from public.agent_runs where idempotency_key=%s", f"run:{wid}:a1")[
            0
        ][0]
        == "failed"
    )


def test_scan_lock_prevents_two_concurrent_scans_for_one_owner(pg_dsn, owner):
    add_fixture_sources(pg_dsn, "board-a")
    wid = enqueue(pg_dsn, "scan_manual:recovery:5")
    with psycopg.connect(pg_dsn, autocommit=True) as holder:
        assert holder.execute(
            "select pg_try_advisory_lock(hashtextextended(%s, 0))",
            (db.SCAN_LOCK_NAMESPACE + str(C),),
        ).fetchone()[0]
        with db.connect(pg_dsn) as conn:
            assert process_one(conn, settings(pg_dsn)) is True
        status, last_error = q(
            pg_dsn, "select status, last_error from public.work_items where id=%s", wid
        )[0]
        assert status == "queued" and last_error.startswith("SCAN_BUSY")
        assert q(pg_dsn, "select count(*) from public.agent_runs where owner_id=%s", C)[0][0] == 0
        assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 0


def test_completion_is_fenced_to_the_lease_holder(pg_dsn, owner):
    wid = enqueue(pg_dsn, "hb:fence")
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "update public.work_items set status='leased', leased_by='other' where id=%s", (wid,)
        )
    with db.connect(pg_dsn) as conn:
        assert db.complete_work_item(conn, wid, worker_id="me") is False
        item = db.WorkItem(wid, C, "scan_manual", {}, 1, 3)
        assert db.fail_work_item(conn, item, "x", worker_id="me") == "not_owner"
    assert q(pg_dsn, "select status, leased_by from public.work_items where id=%s", wid)[0] == (
        "leased",
        "other",
    )


def test_no_application_side_effects(pg_dsn, owner):
    add_fixture_sources(pg_dsn, "board-a")
    enqueue(pg_dsn, "scan_manual:recovery:6")
    with db.connect(pg_dsn) as conn:
        process_one(conn, settings(pg_dsn))
    for table in ("applications", "application_packages", "approvals"):
        assert q(pg_dsn, f"select count(*) from public.{table} where owner_id=%s", C)[0][0] == 0
    assert (
        q(pg_dsn, "select count(*) from public.work_items where kind='execute_application'")[0][0]
        == 0
    )


# ---- concern 1: a single source longer than the lease; bounded execution ------------------------------------------
def fast(dsn: str, **kw) -> Settings:
    base = {
        "WORKER_LEASE_SECONDS": 30,
        "WORKER_HEARTBEAT_SECONDS": 0.2,
        "WORKER_SCAN_MAX_SECONDS": 600,
    }
    return Settings(WORKER_ID="w-test", SUPABASE_DATABASE_URL=dsn, **(base | kw))


def test_heartbeat_renews_the_lease_inside_one_long_source(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a")
    wid = enqueue(pg_dsn, "scan_manual:hb:1")
    seen = {}

    def long_source():
        # the lease is about to run out in the middle of this source (no source boundary in between)
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            c.execute(
                "update public.work_items set lease_expires_at = now() + interval '1 second' where id=%s",
                (wid,),
            )
        time.sleep(1.5)
        seen["left"] = q(
            pg_dsn,
            "select extract(epoch from lease_expires_at - now()) from public.work_items where id=%s",
            wid,
        )[0][0]

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({1: long_source}))
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, fast(pg_dsn)) is True
    assert float(seen["left"]) > 20, (
        "the heartbeat renewed the lease while the source was still running"
    )
    assert q(pg_dsn, "select status from public.work_items where id=%s", wid)[0][0] == "succeeded"


def test_heartbeat_detects_a_lost_lease_mid_source(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a", "board-b")
    wid = enqueue(pg_dsn, "scan_manual:hb:2")

    def takeover_then_keep_working():
        with psycopg.connect(pg_dsn, autocommit=True) as c:
            c.execute("update public.work_items set leased_by='other-worker' where id=%s", (wid,))
        time.sleep(0.8)  # heartbeat (0.2 s) notices before the source ends

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({1: takeover_then_keep_working}))
    with db.connect(pg_dsn) as conn:
        assert process_one(conn, fast(pg_dsn)) is True
    assert q(pg_dsn, "select status, leased_by from public.work_items where id=%s", wid)[0] == (
        "leased",
        "other-worker",
    )
    status, errors = q(
        pg_dsn,
        "select status, errors from public.agent_runs where idempotency_key=%s",
        f"run:{wid}:a1",
    )[0]
    assert status == "failed" and "heartbeat lost the lease" in errors[-1]["message"]
    # fenced: after losing the lease the worker commits nothing more (source 1 is rolled back; the new owner rescans)
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 0


def test_scan_deadline_interrupts_and_records_a_truthful_failure(pg_dsn, owner, monkeypatch):
    add_fixture_sources(pg_dsn, "board-a")
    wid = enqueue(pg_dsn, "scan_manual:hb:3")

    def stuck_source():
        end = time.monotonic() + 10
        while time.monotonic() < end:  # a source that would run far past the deadline
            time.sleep(0.05)

    monkeypatch.setitem(REGISTRY, "fixture", HookedFixture({1: stuck_source}))
    started = time.monotonic()
    with (
        db.connect(pg_dsn) as conn,
        pytest.raises(WorkerInterrupted, match="WORKER_SCAN_MAX_SECONDS=1"),
    ):
        process_one(conn, fast(pg_dsn, WORKER_SCAN_MAX_SECONDS=1))
    assert time.monotonic() - started < 6, (
        "bounded: interrupted near the deadline, not after the source"
    )
    status, last_error = q(
        pg_dsn, "select status, last_error from public.work_items where id=%s", wid
    )[0]
    assert status == "dead" and "WORKER_SCAN_MAX_SECONDS" in last_error
    run_status, errors = q(
        pg_dsn,
        "select status, errors from public.agent_runs where idempotency_key=%s",
        f"run:{wid}:a1",
    )[0]
    assert run_status == "failed" and errors[-1]["code"] == "DEADLINE"
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 0


# ---- concern 2: `--once scan` cannot bypass the queue, lock, lease or attempt tracking ----------------------------
@pytest.fixture()
def worker_env(pg_dsn, monkeypatch):
    for k, val in {
        "SUPABASE_DATABASE_URL": pg_dsn,
        "WORKER_ID": "w-once",
        "SUBMISSION_MODE": "disabled",
        "DAILY_APPLICATION_LIMIT": "0",
        "ENABLE_REAL_JOB_FETCH": "false",
        "MODEL_CALLS_ENABLED": "false",
    }.items():
        monkeypatch.setenv(k, val)
    previous = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, previous)


def test_once_scan_runs_through_the_queue_with_attempt_tracking(pg_dsn, owner, worker_env):
    add_fixture_sources(pg_dsn, "board-a")
    assert worker.main(["--once", "scan"]) == 0
    items = q(
        pg_dsn,
        "select id, kind, status, attempts, idempotency_key from public.work_items where owner_id=%s",
        C,
    )
    assert len(items) == 1
    iid, kind, status, attempts, key = items[0]
    assert (kind, status, attempts) == ("scan_manual", "succeeded", 1) and key.startswith(
        f"scan_manual:{C}:"
    )
    runs = dict(
        q(pg_dsn, "select idempotency_key, status from public.agent_runs where owner_id=%s", C)
    )
    assert runs == {f"run:{iid}:a1": "success"}, "per-attempt run key, no direct run_scan key"
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 12


def test_once_scan_respects_the_scan_lock(pg_dsn, owner, worker_env):
    add_fixture_sources(pg_dsn, "board-a")
    with psycopg.connect(pg_dsn, autocommit=True) as holder:
        holder.execute(
            "select pg_advisory_lock(hashtextextended(%s, 0))", (db.SCAN_LOCK_NAMESPACE + str(C),)
        )
        assert worker.main(["--once", "scan"]) == 1
    status, last_error = q(
        pg_dsn, "select status, last_error from public.work_items where owner_id=%s", C
    )[0]
    assert status == "queued" and last_error.startswith("SCAN_BUSY")
    assert q(pg_dsn, "select count(*) from public.agent_runs where owner_id=%s", C)[0][0] == 0
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", C)[0][0] == 0


def test_once_scan_only_processes_its_own_item(pg_dsn, owner, worker_env):
    other = enqueue(pg_dsn, "scan_manual:someone-else")
    add_fixture_sources(pg_dsn, "board-a")
    worker.main(["--once", "scan"])
    assert q(pg_dsn, "select status, attempts from public.work_items where id=%s", other)[0] == (
        "queued",
        0,
    )
