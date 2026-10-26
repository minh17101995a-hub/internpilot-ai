"""Synthetic write benchmark (scripts/p2_hosted_validate.py --phase bench) through the real worker, in-process.

Covers: rows generated, inserted once, rescan idempotent, timings recorded per source, benchmark source disabled
afterwards (also on failure), refusal while a live source is enabled, and no application side effects.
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
B = uuid.UUID("abababab-abab-4bab-8bab-abababababab")


@pytest.fixture()
def v(pg_dsn, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "p2_validate_bench", REPO / "scripts" / "p2_hosted_validate.py"
    )
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_validate_bench"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    m.LINES.clear()

    def in_process_worker(tag, extra_env, dsn):
        assert extra_env.get("ENABLE_REAL_JOB_FETCH") == "false"
        settings = Settings(
            WORKER_ID=f"p2-hosted-{tag}", SUPABASE_DATABASE_URL=dsn, WORKER_HEARTBEAT_SECONDS=30
        )
        with wdb.connect(dsn) as c:
            while process_one(c, settings):
                pass
        return 0, "exited", "", m.ROOT / "checklists" / "evidence" / "in-process.txt"

    monkeypatch.setattr(m, "run_worker", in_process_worker)
    return m


@pytest.fixture()
def owner(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into auth.users(id,email) values (%s,'b@example.test') on conflict do nothing",
            (B,),
        )
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (B,))
    yield B
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        for t in ("jobs", "job_sources", "work_items", "agent_runs"):
            c.execute(f"delete from public.{t} where owner_id=%s", (B,))
        c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
        c.execute("delete from public.audit_events where owner_id=%s", (B,))
        c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
        c.execute("delete from public.app_owner where owner_id=%s", (B,))


def q(dsn, sql, *args):
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute(sql, args).fetchall()


def test_bench_inserts_once_rescans_idempotently_and_disables_its_source(pg_dsn, owner, v):
    with v.connect(pg_dsn) as conn:
        v.phase_bench(conn, pg_dsn, "t1", 300)
    failed = [n for n, ok, _ in v.RESULTS if not ok]
    assert failed == [], failed
    assert (
        q(
            pg_dsn,
            "select count(*) from public.jobs where owner_id=%s and employer='Example Benchmark Co'",
            B,
        )[0][0]
        == 300
    )
    assert (
        q(
            pg_dsn,
            "select enabled from public.job_sources where owner_id=%s and site_token='synthetic-bench'",
            B,
        )[0][0]
        is False
    )
    summaries = q(
        pg_dsn,
        "select source_summary from public.agent_runs where owner_id=%s order by started_at",
        B,
    )
    assert len(summaries) == 2
    for (ssum,) in summaries:
        (src,) = ssum.values()
        assert src["persist_ms"] >= 0 and src["duration_ms"] >= src["persist_ms"]
    text = "\n".join(v.LINES)
    assert "projection for the live scan" in text and "rows/s" in text
    for t in ("applications", "application_packages", "approvals"):
        assert q(pg_dsn, f"select count(*) from public.{t} where owner_id=%s", B)[0][0] == 0


def test_bench_refuses_while_a_live_source_is_enabled(pg_dsn, owner, v):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,'greenhouse','stripe',true,'{}'::jsonb)",
            (B,),
        )
    with v.connect(pg_dsn) as conn:
        v.phase_bench(conn, pg_dsn, "t2", 50)
    assert q(pg_dsn, "select count(*) from public.work_items where owner_id=%s", B)[0][0] == 0
    assert q(pg_dsn, "select count(*) from public.jobs where owner_id=%s", B)[0][0] == 0


def test_bench_source_disabled_even_when_the_scan_fails(pg_dsn, owner, v, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("worker crashed")

    monkeypatch.setattr(v, "run_worker", broken)
    with v.connect(pg_dsn) as conn, pytest.raises(RuntimeError):
        v.phase_bench(conn, pg_dsn, "t3", 20)
    assert (
        q(
            pg_dsn,
            "select enabled from public.job_sources where owner_id=%s and site_token='synthetic-bench'",
            B,
        )[0][0]
        is False
    )


def test_bench_rows_are_bounded(pg_dsn, owner, v):
    assert v.BENCH_MAX_ROWS == 5000


def test_bench_reports_timings_headroom_and_flags_rows_synthetic(pg_dsn, owner, v):
    with v.connect(pg_dsn) as conn:
        v.phase_bench(conn, pg_dsn, "t5", 120)
    assert [n for n, ok, _ in v.RESULTS if not ok] == []
    text = "\n".join(v.LINES)
    assert "discover=" in text and "write=" in text and "rows/s" in text and "headroom:" in text
    flagged = q(
        pg_dsn,
        "select count(*) from public.jobs where owner_id=%s and (raw_metadata->>'synthetic')::boolean",
        B,
    )
    assert flagged[0][0] == 120
    names = [n for n, _, _ in v.RESULTS]
    for expected in (
        "no unfinished work items remain",
        "no agent run is still running",
        "no worker database session is open",
        "per-owner scan lock is free",
        "benchmark source disabled afterwards",
    ):
        assert expected in names
