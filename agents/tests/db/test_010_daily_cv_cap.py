"""Proposal 010, the daily CV cap in the database (docs/v2/55, section 31), on the local throwaway PostgreSQL.

007 and 010 are applied inside each test's own transaction (rolled back by the fixture); the concurrency test uses a
scratch database of its own, dropped at the end. Nothing here touches a hosted project.

- 010 applies, is re-runnable, leaves exactly what verify_010 expects, and its rollback removes it
- reserve_cv_slot: ten a day, the eleventh refused, the same version never counted twice, a refused call leaves nothing
- the day is the local date in Asia/Singapore; another day's count does not limit today
- only the worker's role can call the functions; no API role can touch the tables
- after 009, 007, 008 and 010 the grant picture is exactly the combined target, role by role
- concurrent runs can never take more than ten slots
"""

from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from conftest import expect_error

from internpilot import dbcheck, privileges, privprobe
from internpilot.privileges import grant_model
from internpilot.rehearsal import stub_sql

REPO = Path(__file__).resolve().parents[3]
ROLES = ("public", "anon", "authenticated", "service_role")


def apply_010(db: Any) -> None:
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_007)
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_010)


def reserve(db: Any, job: str, version: int = 1) -> dict[str, Any]:
    value: dict[str, Any] = db.execute("select public.reserve_cv_slot(%s, %s)", (job, version)).fetchone()[0]
    return value


def test_010_applies_reruns_and_its_rollback_removes_it(db, actors) -> None:
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_007)
    assert dbcheck.no_010_objects(db)[1]
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_010)
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_010)                          # re-runnable: nothing changes the second time
    assert [n for n, ok, _ in dbcheck.verify_010(db) if not ok] == []
    dbcheck.apply_sql(db, dbcheck.ROLLBACK_010)
    assert dbcheck.no_010_objects(db)[1]


def test_ten_a_day_the_eleventh_refused_and_a_version_counted_once(db, actors) -> None:
    apply_010(db)
    actors.as_service()
    got = [reserve(db, f"greenhouse:synthetic:{i}") for i in range(10)]
    assert all(r["reserved"] and not r["already"] for r in got) and [r["used"] for r in got] == list(range(1, 11))
    eleventh = reserve(db, "greenhouse:synthetic:10")
    assert eleventh["reserved"] is False and eleventh["reason"] == "DAILY_CAP_REACHED" and eleventh["cap"] == 10
    again = reserve(db, "greenhouse:synthetic:3")                       # the same version: no second slot
    assert again["reserved"] and again["already"]
    today = db.execute("select public.cv_cap_today()").fetchone()[0]
    assert today["used"] == 10 and today["cap"] == 10
    assert actors.peek("select count(*) from public.cv_daily_ledger")[0] == 10       # the refused call left no row


def test_the_day_is_singapore_local_and_another_day_does_not_count(db, actors) -> None:
    apply_010(db)
    sg = db.execute("select ((now() at time zone 'Asia/Singapore')::date)::text").fetchone()[0]
    db.execute("insert into public.cv_daily_counts(owner_id, local_date, used) values (%s, %s::date - 1, 10)", (actors.A, sg))
    actors.as_service()
    r = reserve(db, "greenhouse:synthetic:1")
    assert r["reserved"] and r["local_date"] == sg and r["used"] == 1


def test_only_the_worker_role_can_call_and_no_api_role_touches_the_tables(db, actors) -> None:
    apply_010(db)
    actors.as_user(actors.A)
    expect_error(db, "select public.reserve_cv_slot('greenhouse:synthetic:1', 1)", contains="permission denied")
    expect_error(db, "select public.cv_cap_today()", contains="permission denied")
    expect_error(db, "select * from public.cv_daily_ledger", contains="permission denied")
    actors.as_user(None)
    expect_error(db, "select public.reserve_cv_slot('greenhouse:synthetic:1', 1)", contains="permission denied")
    actors.as_service()
    expect_error(db, "insert into public.cv_daily_counts values (gen_random_uuid(), current_date, 0)",
                 contains="permission denied")
    expect_error(db, "select public.reserve_cv_slot('', 1)", contains="VALIDATION")
    expect_error(db, "select public.reserve_cv_slot('greenhouse:synthetic:1', 0)", contains="VALIDATION")
    assert reserve(db, "greenhouse:synthetic:1")["reserved"]


def after_009(db: Any) -> None:
    if grant_model(db) != "009":
        pytest.skip("proposal 009 is not applied on this profile (the live project has it)")


def test_after_009_007_008_and_010_the_matrix_is_exactly_the_combined_target(db) -> None:
    after_009(db)
    for path in (dbcheck.PROPOSAL_007, dbcheck.PROPOSAL_008, dbcheck.PROPOSAL_010):
        dbcheck.apply_sql(db, path)
    m = privileges.matrix(db)
    assert privileges.audit(m, privileges.TARGET_010) == []
    assert privileges.exposures(m) == list(privileges.ACCEPTED_EXPOSURES_009)      # 010 adds no exposure


@pytest.mark.parametrize("role", ROLES)
def test_after_010_each_role_can_do_exactly_the_combined_target(db, role) -> None:
    after_009(db)
    for path in (dbcheck.PROPOSAL_007, dbcheck.PROPOSAL_008, dbcheck.PROPOSAL_010):
        dbcheck.apply_sql(db, path)
    observed = privprobe.probe(db, role)
    assert privprobe.compare(observed, privprobe.target_010(role, db)) == []
    assert privprobe.compare(observed, privprobe.declared(db, role)) == []
    assert set(privileges.FUNCTIONS_010) <= set(observed["functions"]) if role == "service_role" else \
        not set(privileges.FUNCTIONS_010) & set(observed["functions"])


def test_concurrent_runs_never_take_more_than_ten(pg_dsn) -> None:
    if "dbname=internpilot_test" not in pg_dsn:
        pytest.skip("needs the local throwaway server (a scratch database is created and dropped)")
    admin, name = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres"), f"cap_{uuid.uuid4().hex[:8]}"
    scratch = pg_dsn.replace("dbname=internpilot_test", f"dbname={name}")
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f"create database {name}")
    try:
        with psycopg.connect(scratch, autocommit=True) as c:
            version = c.execute("select current_setting('server_version_num')::int").fetchone()[0]
            c.execute(stub_sql("legacy", version))                      # roles are cluster-wide: created once
            for m in sorted((REPO / "supabase" / "migrations").glob("*.sql")):
                c.execute(m.read_text())
            for path in (dbcheck.PROPOSAL_007, dbcheck.PROPOSAL_010):
                c.execute(path.read_text())
            owner = uuid.uuid4()
            c.execute("insert into auth.users(id, email) values (%s, 'owner@example.test')", (owner,))
            c.execute("insert into public.app_owner(owner_id) values (%s)", (owner,))
        start, results, errors = threading.Barrier(14), [], []

        def one(i: int) -> None:
            try:
                with psycopg.connect(scratch, autocommit=True) as conn:
                    start.wait(timeout=30)
                    results.append(conn.execute("select public.reserve_cv_slot(%s, 1)",
                                                (f"greenhouse:synthetic:{i % 12}",)).fetchone()[0])
            except Exception as e:                                       # noqa: BLE001 - reported below
                errors.append(repr(e))

        threads = [threading.Thread(target=one, args=(i,)) for i in range(14)]   # 12 keys; two asked twice at once
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert not errors, errors
        fresh = [r for r in results if r["reserved"] and not r["already"]]
        assert len(fresh) == 10 and sum(1 for r in results if not r["reserved"]) >= 2
        with psycopg.connect(scratch, autocommit=True) as c:
            assert c.execute("select used from public.cv_daily_counts").fetchone()[0] == 10
            assert c.execute("select count(*) from public.cv_daily_ledger").fetchone()[0] == 10
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(f"drop database if exists {name} with (force)")
