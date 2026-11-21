"""P4.4 G-C3: the G-D grant fix plan for proposal 007 (db/proposals/007_gd_grant_fix.plan.sql), applied right after 007
inside a rolled-back transaction, on whatever profile the harness built (legacy or 2026 defaults, with or without 009).

007 itself is unchanged: its strict expected failure (test_v2_pipeline_proposal.py, the worker-role path) stays until
G-D folds this plan into 007. Here the same path passes on every profile, and 007's privileges no longer depend on the
project's default privileges in either direction.
"""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from test_v2_pipeline_proposal import P007, STRANGER, O, job, refuse, to_shortlisted

from internpilot import dbcheck, privprobe
from internpilot.dbcheck import (
    EVALUATION_COLUMNS,
    PIPELINE_FUNCTIONS,
    PIPELINE_TABLES,
    TRIGGER_FUNCTIONS,
)

REPO = Path(__file__).resolve().parents[3]
PLAN = REPO / "db" / "proposals" / "007_gd_grant_fix.plan.sql"
ROLES = ("public", "anon", "authenticated", "service_role")


@pytest.fixture()
def conn(pg_dsn):
    with psycopg.connect(pg_dsn, autocommit=False) as c:
        c.execute("insert into auth.users(id,email) values (%s,'o@example.test'),(%s,'s@example.test') on conflict do nothing", (O, STRANGER))
        c.execute("delete from public.app_owner")
        c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
        c.execute(P007.read_text())
        c.execute(PLAN.read_text())
        yield c
        c.rollback()


def test_the_worker_role_writes_evaluation_fields_only_on_every_profile(conn):
    j, spare = job(conn, 1), job(conn, 2)
    to_shortlisted(conn, j)
    conn.execute("set local role service_role")
    conn.execute("update public.opportunity_pipeline set score = 70.0, conditions = '[\"x\"]'::jsonb where owner_id=%s and job_id=%s", (O, j))
    refuse(conn, "update public.opportunity_pipeline set state='CV_DRAFTED' where job_id=%s", (j,), "permission denied")
    refuse(conn, "update public.opportunity_pipeline set job_id=%s where job_id=%s", (spare, j), "permission denied")
    refuse(conn, "delete from public.opportunity_pipeline where job_id=%s", (j,), "permission denied")
    refuse(conn, "insert into public.opportunity_pipeline(owner_id, job_id) values (%s,%s)", (O, spare), "permission denied")
    refuse(conn, "select score from public.opportunity_pipeline where job_id=%s", (j,), "permission denied")   # keys only
    refuse(conn, "insert into public.job_snapshots(owner_id, job_id) values (%s,%s)", (O, j), "permission denied")
    refuse(conn, "truncate public.pipeline_transitions", None, "permission denied")
    conn.execute("reset role")
    assert conn.execute("select score from public.opportunity_pipeline where job_id=%s", (j,)).fetchone()[0] == 70


def test_007_privileges_no_longer_depend_on_the_project_defaults(conn):
    seq = conn.execute("select pg_get_serial_sequence('public.opportunity_events', 'seq')").fetchone()[0].split(".")[-1]
    for role in ROLES:
        observed = privprobe.probe(conn, role)
        assert privprobe.compare(observed, privprobe.declared(conn, role)) == [], role
        for t in PIPELINE_TABLES:
            assert observed["tables"][t] == (["SELECT"] if role == "authenticated" else []), (role, t, observed["tables"][t])
            assert t not in observed["lock_access_exclusive"], (role, t)
        cols = sorted(tuple(c) for c in observed["columns"] if c[0] in PIPELINE_TABLES)
        assert cols == (sorted(("opportunity_pipeline", c, "UPDATE") for c in EVALUATION_COLUMNS) if role == "service_role" else []), role
        assert observed["sequences"][seq] == [], role
        fns = {f.split("(")[0] for f in observed["functions"]}
        want = {f.split("(")[0] for f in PIPELINE_FUNCTIONS} if role in ("authenticated", "service_role") else set()
        assert fns & {f.split("(")[0] for f in PIPELINE_FUNCTIONS} == want, role
        for f in TRIGGER_FUNCTIONS:
            assert not conn.execute("select has_function_privilege(%s, %s, 'execute')", (role, f"public.{f}")).fetchone()[0], (role, f)
    assert all(ok for _, ok, _ in dbcheck.verify_007_privileges(conn))


def test_the_owner_paths_and_row_level_security_are_unchanged(conn):
    j = job(conn, 1)
    conn.execute("set local role authenticated")
    conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(O),))
    assert conn.execute("select public.pipeline_register(%s)", (j,)).fetchone()[0] is True
    assert conn.execute("select count(*) from public.opportunity_pipeline").fetchone()[0] == 1
    assert conn.execute("select count(*) from public.opportunity_events").fetchone()[0] >= 1
    assert conn.execute("select count(*) from public.pipeline_transitions").fetchone()[0] > 0
    conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(STRANGER),))
    assert conn.execute("select count(*) from public.opportunity_pipeline").fetchone()[0] == 0
    refuse(conn, "select public.pipeline_register(%s)", (j,), "NOT_OWNER")
    conn.execute("set local role anon")
    refuse(conn, "select count(*) from public.opportunity_pipeline", None, "permission denied")


def test_the_plan_is_rerunnable_and_changes_privileges_only(conn):
    from internpilot.privileges import acl_snapshot

    grants = ("table_grants", "column_grants", "function_grants")
    acl, cat = sorted(map(tuple, acl_snapshot(conn))), dbcheck.catalogue_snapshot(conn)
    conn.execute(PLAN.read_text())
    assert sorted(map(tuple, acl_snapshot(conn))) == acl
    assert {k: v for k, v in dbcheck.catalogue_snapshot(conn).items() if k not in grants} == {k: v for k, v in cat.items() if k not in grants}
