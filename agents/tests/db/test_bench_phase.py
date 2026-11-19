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


# ---- dry-run-first cleanup of exactly the benchmark rows ---------------------------------------------------------
def _seed_bench(pg_dsn, v, rows):
    with v.connect(pg_dsn) as conn:
        v.phase_bench(conn, pg_dsn, "seed", rows)
    v.RESULTS.clear()
    v.LINES.clear()


def _counts(pg_dsn):
    return q(
        pg_dsn,
        "select (select count(*) from public.jobs where owner_id=%s and employer='Example Benchmark Co'),"
        " (select count(*) from public.jobs where owner_id=%s and employer<>'Example Benchmark Co'),"
        " (select count(*) from public.audit_events where owner_id=%s and event_type='benchmark_rows_deleted')",
        B,
        B,
        B,
    )[0]


def test_cleanup_dry_run_changes_nothing(pg_dsn, owner, v):
    _seed_bench(pg_dsn, v, 40)
    before = _counts(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=False, expected=40)
    assert _counts(pg_dsn) == before
    assert any("DRY RUN complete" in line for line in v.LINES)
    assert all(ok for n, ok, _ in v.RESULTS if n.startswith("precondition"))


def test_cleanup_deletes_exactly_the_benchmark_rows_and_audits(pg_dsn, owner, v):
    _seed_bench(pg_dsn, v, 40)
    with psycopg.connect(pg_dsn, autocommit=True) as c:  # an unrelated synthetic board must survive
        c.execute(
            "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,'fixture','synthetic-board',false,'{}'::jsonb)",
            (B,),
        )
    others_before = _counts(pg_dsn)[1]
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=40)
    assert [n for n, ok, _ in v.RESULTS if not ok] == []
    bench, others, audits = _counts(pg_dsn)
    assert (bench, audits) == (0, 1)
    assert others == others_before, "no other job touched"
    assert (
        q(
            pg_dsn,
            "select enabled from public.job_sources where owner_id=%s and site_token='synthetic-bench'",
            B,
        )[0][0]
        is False
    )


def test_cleanup_refuses_when_count_differs(pg_dsn, owner, v):
    _seed_bench(pg_dsn, v, 40)
    before = _counts(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=2400)
    assert _counts(pg_dsn) == before
    assert any(n == "precondition: exactly 2400 rows in scope" and not ok for n, ok, _ in v.RESULTS)


def test_cleanup_refuses_when_a_benchmark_job_is_referenced(pg_dsn, owner, v):
    """applications/job_evaluations cascade on job delete: any reference must block the cleanup."""
    _seed_bench(pg_dsn, v, 40)
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        job_id = c.execute(
            "select id from public.jobs where owner_id=%s and employer='Example Benchmark Co' limit 1",
            (B,),
        ).fetchone()[0]
        c.execute(
            "set session_replication_role = replica"
        )  # bypass the profile FK for this synthetic reference only
        c.execute(
            "insert into public.job_evaluations(owner_id, job_id, profile_id, eligibility) values (%s,%s,%s,'needs_review')",
            (B, job_id, uuid.uuid4()),
        )
    before = _counts(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=40)
    assert _counts(pg_dsn) == before
    assert any("job_evaluations" in n and not ok for n, ok, _ in v.RESULTS)


def test_cleanup_refuses_while_the_benchmark_source_is_enabled(pg_dsn, owner, v):
    _seed_bench(pg_dsn, v, 40)
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "update public.job_sources set enabled=true where owner_id=%s and site_token='synthetic-bench'",
            (B,),
        )
    before = _counts(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=40)
    assert _counts(pg_dsn) == before


def test_only_generated_fixtures_are_synthetic_not_manual_jobs():
    from internpilot.scan import SYNTHETIC_PROVIDERS

    assert SYNTHETIC_PROVIDERS == frozenset({"fixture"})


# ---- live-phase fixture integrity check counts per source (regression: 11:00 live run reported a false FAIL) ------
def test_fixture_integrity_counts_the_board_separately_from_benchmark_rows(pg_dsn, owner, v):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,'fixture','synthetic-board',true,'{}'::jsonb)",
            (B,),
        )
    with v.connect(pg_dsn) as conn:
        v.phase_bench(conn, pg_dsn, "fi", 30)  # scans the 12-row board and adds 30 benchmark rows
    v.RESULTS.clear()
    with v.connect(pg_dsn) as conn:
        v.fixture_integrity_checks(conn, B)
    assert [n for n, ok, _ in v.RESULTS if not ok] == [], "12 board rows + benchmark rows must pass"
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute(
            "delete from public.jobs where id = (select j.id from public.jobs j join public.job_sources s on s.id=j.source_id "
            "where j.owner_id=%s and s.site_token='synthetic-board' limit 1)",
            (B,),
        )
    v.RESULTS.clear()
    with v.connect(pg_dsn) as conn:
        v.fixture_integrity_checks(conn, B)
    assert any(
        n == "synthetic-board still holds its 12 fixture rows" and not ok for n, ok, _ in v.RESULTS
    )
