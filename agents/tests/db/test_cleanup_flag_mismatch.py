"""Benchmark cleanup (scripts/p2_hosted_validate.py --phase cleanup-bench) in the exact hosted shape found on 2026-10-26:
2,400-style benchmark rows written before raw_metadata.synthetic existed (flag absent), 12 fixture-board rows flagged
true, live rows flagged false. Verifies: the dry run changes nothing and proves the mismatches are all inside the
cleanup scope; the approved run deletes only benchmark rows, leaves every other job, source, work item, run and audit
row byte-identical, appends one audit event, and the breakdown then passes with --post-cleanup.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
O = uuid.UUID("efefefef-efef-4fef-8fef-efefefefefef")
N_BENCH = 40


@pytest.fixture()
def v():
    spec = importlib.util.spec_from_file_location("p2_validate_cleanup", REPO / "scripts" / "p2_hosted_validate.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["p2_validate_cleanup"] = m
    spec.loader.exec_module(m)
    m.RESULTS.clear()
    m.LINES.clear()
    return m


def _ins(c, src, ext, employer, meta, desc="JD text"):
    c.execute(
        "insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, location, original_url,"
        " description_text, status, internship_type, raw_metadata) values (%s,%s,%s,%s,%s,'Role','Singapore','https://example.test/j',%s,'open','internship',%s)",
        (O, src, ext, f"k-{src}-{ext}", employer, desc, json.dumps(meta)),
    )


@pytest.fixture()
def hosted_shape(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("insert into auth.users(id,email) values (%s,'e@example.test') on conflict do nothing", (O,))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        src = {}
        for prov, tok, en in [("fixture", "synthetic-board", True), ("fixture", "synthetic-bench", False), ("greenhouse", "stripe", False)]:
            src[tok] = c.execute("insert into public.job_sources(owner_id, provider, site_token, enabled, config) values (%s,%s,%s,%s,'{\"company_name\":\"x\"}') returning id", (O, prov, tok, en)).fetchone()[0]
        for i in range(12):
            _ins(c, src["synthetic-board"], f"fx-{i}", "Synthetic Co", {"provider": "fixture", "synthetic": True, "location_signal": "singapore"})
        for i in range(N_BENCH):  # written before the flag existed: no "synthetic" key
            _ins(c, src["synthetic-bench"], f"bench-{i:05d}", "Example Benchmark Co", {"provider": "fixture", "location_signal": "singapore"})
        for i in range(7):
            _ins(c, src["stripe"], f"live-{i}", "Stripe", {"provider": "greenhouse", "synthetic": False, "location_signal": "singapore", "jd_status": "included"})
        c.execute("select public.log_audit(%s,'system','scan_completed','job_source',%s,'{}'::jsonb)", (O, src["stripe"]))
    yield src
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        for t in ("jobs", "job_sources", "work_items", "agent_runs"):
            c.execute(f"delete from public.{t} where owner_id=%s", (O,))
        c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
        c.execute("delete from public.audit_events where owner_id=%s", (O,))
        c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
        c.execute("delete from public.app_owner where owner_id=%s", (O,))


def _all(dsn):
    with psycopg.connect(dsn, autocommit=True) as c:
        return {t: c.execute(f"select md5(coalesce(string_agg(x::text,'|' order by x::text),'')) from public.{t} x where owner_id=%s", (O,)).fetchone()[0]
                for t in ("jobs", "job_sources", "work_items", "agent_runs", "audit_events")}


def _failed(v):
    return [n for n, ok, _ in v.RESULTS if not ok]


def test_breakdown_shows_mismatch_is_exactly_the_unflagged_benchmark_rows(pg_dsn, hosted_shape, v):
    with v.connect(pg_dsn) as conn:
        v.phase_breakdown(conn)
    out = "\n".join(v.LINES)
    assert f"mismatch detail: fixture:synthetic-bench raw_metadata.synthetic=(not recorded) → {N_BENCH}" in out
    assert _failed(v) == ["stored synthetic flag agrees with source provider (fixture <=> synthetic=true)"]


def test_dry_run_changes_nothing_and_proves_scope(pg_dsn, hosted_shape, v):
    before = _all(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=False, expected=N_BENCH)
    assert _all(pg_dsn) == before
    assert _failed(v) == []
    out = "\n".join(v.LINES)
    assert f"inside the cleanup scope (flag absent/not true)={N_BENCH}" in out
    assert "every table with a foreign key to jobs is covered" in out
    assert "DRY RUN complete: nothing changed" in out


def test_dry_run_refuses_when_a_mismatch_exists_outside_scope(pg_dsn, hosted_shape, v):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        c.execute("update public.jobs set raw_metadata = raw_metadata - 'synthetic' where owner_id=%s and external_job_id='fx-0'", (O,))
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=N_BENCH)
    assert "precondition: no synthetic-flag mismatch outside the cleanup scope (cleanup alone restores consistency)" in _failed(v)
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        assert c.execute("select count(*) from public.jobs where owner_id=%s and external_job_id like 'bench-%%'", (O,)).fetchone()[0] == N_BENCH


def test_refuses_when_count_differs(pg_dsn, hosted_shape, v):
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=N_BENCH + 1)
    assert any("exactly" in n for n in _failed(v))
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        assert c.execute("select count(*) from public.jobs where owner_id=%s", (O,)).fetchone()[0] == 12 + N_BENCH + 7


def test_approved_cleanup_keeps_everything_else_and_breakdown_passes(pg_dsn, hosted_shape, v):
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        keep_jobs = c.execute("select md5(string_agg(j::text,'|' order by j.id)) from public.jobs j where owner_id=%s and external_job_id not like 'bench-%%'", (O,)).fetchone()[0]
    before = _all(pg_dsn)
    with v.connect(pg_dsn) as conn:
        v.phase_cleanup_bench(conn, approve=True, expected=N_BENCH)
    assert _failed(v) == [], _failed(v)
    after = _all(pg_dsn)
    for t in ("job_sources", "work_items", "agent_runs"):
        assert after[t] == before[t], t
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        assert c.execute("select md5(string_agg(j::text,'|' order by j.id)) from public.jobs j where owner_id=%s", (O,)).fetchone()[0] == keep_jobs
        ev = c.execute("select event_type, metadata->>'deleted' from public.audit_events where owner_id=%s order by id", (O,)).fetchall()
        assert ev == [("scan_completed", None), ("benchmark_rows_deleted", str(N_BENCH))]
    v.RESULTS.clear(); v.LINES.clear()
    with v.connect(pg_dsn) as conn:
        v.phase_breakdown(conn, expect_real=7, post_cleanup=True)
    assert _failed(v) == [], _failed(v)


def test_keep_set_guard_rolls_back(pg_dsn, hosted_shape, v, monkeypatch):
    real = v._keep_fingerprint
    calls = {"n": 0}

    def tampered(conn, owner, sid, audit_max):
        calls["n"] += 1
        fp = real(conn, owner, sid, audit_max)
        if calls["n"] == 2:  # the in-transaction re-check
            fp["work_items"] = ("tampered",)
        return fp

    monkeypatch.setattr(v, "_keep_fingerprint", tampered)
    with v.connect(pg_dsn) as conn, pytest.raises(RuntimeError, match="keep-set changed"):
        v.phase_cleanup_bench(conn, approve=True, expected=N_BENCH)
    with psycopg.connect(pg_dsn, autocommit=True) as c:
        assert c.execute("select count(*) from public.jobs where owner_id=%s and external_job_id like 'bench-%%'", (O,)).fetchone()[0] == N_BENCH
