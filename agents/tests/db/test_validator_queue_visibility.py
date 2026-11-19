"""Hosted-fixture failure reproduced and fixed on the local PostgreSQL harness (P2 hosted run 2026-10-25 19:53 SGT).

Symptom: the validation script enqueued scan_manual, the worker reported 'drained 0 item(s)', the item's status read
back as None, no agent_runs / scan_completed / jobs. Cause: scripts/p2_hosted_validate.py opened its connection with
autocommit=False; earlier read-only SELECTs started an implicit transaction, so `with conn.transaction()` around the
source upsert and the enqueue created SAVEPOINTs that were never committed. The worker's separate connection saw an
empty queue, and the script's next rollback discarded the uncommitted rows.

These tests run the real worker (`process_one`) against items enqueued exactly as the script does, and cover the
P2 acceptance criteria end to end. No network: the fixture adapter is local data.
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

from internpilot import db as wdb
from internpilot.config import Settings
from internpilot.worker import process_one

REPO = Path(__file__).resolve().parents[3]
A = uuid.UUID("cccccccc-cccc-4ccc-8ccc-ccccccccccc3")


@pytest.fixture()
def validator():
    spec = importlib.util.spec_from_file_location(
        "p2_hosted_validate_db", REPO / "scripts" / "p2_hosted_validate.py"
    )
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_hosted_validate_db"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    return m


@pytest.fixture()
def owner(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into auth.users(id,email) values (%s,'c@example.test') on conflict do nothing",
            (A,),
        )
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (A,))
    yield A
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("delete from public.jobs where owner_id=%s", (A,))
        c.execute("delete from public.job_sources where owner_id=%s", (A,))
        c.execute("delete from public.work_items where owner_id=%s", (A,))
        c.execute("delete from public.agent_runs where owner_id=%s", (A,))
        c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
        c.execute("delete from public.audit_events where owner_id=%s", (A,))
        c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
        c.execute("delete from public.app_owner where owner_id=%s", (A,))


def _visible_count(dsn: str, key: str) -> int:
    with psycopg.connect(dsn, autocommit=True) as other:
        return other.execute(
            "select count(*) from public.work_items where idempotency_key=%s", (key,)
        ).fetchone()[0]


def test_root_cause_savepoint_enqueue_is_invisible_to_worker(pg_dsn, owner):
    """The old connection mode: a prior SELECT + transaction() block = savepoint; another connection sees nothing."""
    with psycopg.connect(pg_dsn, autocommit=False) as conn:
        conn.execute("select 1").fetchone()  # e.g. phase_connect's read-only checks
        with conn.transaction():  # psycopg 3: savepoint, because a transaction is already open
            conn.execute(
                "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,'old-mode')",
                (owner,),
            )
        assert _visible_count(pg_dsn, "old-mode") == 0, "uncommitted: the worker cannot claim it"
        settings = Settings(WORKER_ID="w-old", SUPABASE_DATABASE_URL=pg_dsn)
        with wdb.connect(pg_dsn) as wconn:
            assert process_one(wconn, settings) is False, "worker drains 0 items"
        conn.rollback()
    assert _visible_count(pg_dsn, "old-mode") == 0, (
        "the rollback discards it: status reads back as None"
    )


def test_validator_enqueue_is_committed_claimed_and_processed(pg_dsn, owner, validator):
    conn = validator.connect(pg_dsn)
    try:
        validator.one(
            conn, "select owner_id from public.app_owner limit 1"
        )  # same read-first pattern as the script
        sid = validator.upsert_source(conn, owner, "fixture", "synthetic-board", {}, "test")
        validator.require_idle(conn, "enqueue")
        with conn.transaction():
            wid = validator.one(
                conn,
                "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)",
                owner,
                "scan_manual:test:1",
            )
        # 1. created and claimable by another connection
        assert validator.committed_status(pg_dsn, wid) == "queued"

        settings = Settings(
            WORKER_ID="w-new", SUPABASE_DATABASE_URL=pg_dsn, ENABLE_REAL_JOB_FETCH=False
        )
        with wdb.connect(pg_dsn) as wconn:
            # 2. the worker drains and processes the intended item
            assert process_one(wconn, settings) is True
            assert process_one(wconn, settings) is False

        def one(sql, *a):
            return validator.one(conn, sql, *a)

        # 3. terminal success status
        assert one("select status from public.work_items where id=%s", wid) == "succeeded"
        # 4. exactly 12 synthetic jobs for the fixture source
        assert (
            one("select count(*) from public.jobs where owner_id=%s and source_id=%s", owner, sid)
            == 12
        )
        assert (
            one(
                "select count(distinct raw_metadata->>'provider') from public.jobs where source_id=%s",
                sid,
            )
            == 1
        )
        assert (
            one("select min(raw_metadata->>'provider') from public.jobs where source_id=%s", sid)
            == "fixture"
        )
        # 5. agent_runs scan record keyed to the work item
        run = conn.execute(
            "select status, result_summary from public.agent_runs where owner_id=%s and idempotency_key=%s",
            (owner, f"run:{wid}:a1"),
        ).fetchone()
        assert run is not None and run[0] == "success" and run[1]["inserted"] == 12
        # 6. scan_completed audit event
        assert (
            one(
                "select count(*) from public.audit_events where owner_id=%s and event_type='scan_completed'",
                owner,
            )
            == 1
        )
        # 7. job source status updated
        src = conn.execute(
            "select last_status, last_run_id is not null from public.job_sources where id=%s",
            (sid,),
        ).fetchone()
        assert src == ("ok", True)

        # 8. a second scan does not duplicate (jobs persisted first, so this is a real dedupe test)
        with conn.transaction():
            wid2 = validator.one(
                conn,
                "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)",
                owner,
                "scan_manual:test:2",
            )
        with wdb.connect(pg_dsn) as wconn:
            assert process_one(wconn, settings) is True
        assert one("select status from public.work_items where id=%s", wid2) == "succeeded"
        assert (
            one("select count(*) from public.jobs where owner_id=%s and source_id=%s", owner, sid)
            == 12
        )
        run2 = conn.execute(
            "select result_summary from public.agent_runs where idempotency_key=%s",
            (f"run:{wid2}:a1",),
        ).fetchone()
        assert run2[0]["inserted"] == 0
        assert (
            one(
                "select count(*) from (select external_job_id from public.jobs where source_id=%s group by 1 having count(*)>1) d",
                sid,
            )
            == 0
        )

        # 9. same idempotency key: same item, no second row, not re-run
        with conn.transaction():
            again = validator.one(
                conn,
                "select public.enqueue_system_work(%s,'scan_manual','{}'::jsonb,%s)",
                owner,
                "scan_manual:test:2",
            )
        assert again == wid2
        assert _visible_count(pg_dsn, "scan_manual:test:2") == 1
        assert one("select status from public.work_items where id=%s", wid2) == "succeeded"
        with wdb.connect(pg_dsn) as wconn:
            assert process_one(wconn, settings) is False

        # 10. discovery never applies
        assert one("select count(*) from public.work_items where kind='execute_application'") == 0
        for t in ("applications", "application_packages", "approvals"):
            assert one(f"select count(*) from public.{t} where owner_id=%s", owner) == 0
    finally:
        conn.close()


def test_require_idle_blocks_savepoint_writes(pg_dsn, validator):
    with psycopg.connect(pg_dsn, autocommit=False) as conn:
        conn.execute("select 1").fetchone()
        with pytest.raises(RuntimeError, match="open transaction"):
            validator.require_idle(conn, "enqueue")
        conn.rollback()
