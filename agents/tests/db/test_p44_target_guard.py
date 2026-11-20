"""P4.4 G-A: the database must prove what it is before anything writes to it (local throwaway PostgreSQL only)."""

from __future__ import annotations

import uuid
from pathlib import Path

import psycopg
import pytest

from internpilot.pipeline.db_sync import NotLocalDatabase, sync_store
from internpilot.pipeline.run import Store
from internpilot.targets import (
    STAGING_MARKER,
    LocalTarget,
    StagingTarget,
    TargetRefused,
    assert_local_connection,
    identify,
    staging_state,
    verify_staging_connection,
    verify_write_target,
    write_staging_marker,
)

STAG_REF, OTHER_REF = "stagstagstagstagstag", "otherotherotherother"


def staging(ref: str = STAG_REF) -> StagingTarget:
    dsn = f"postgresql://postgres.{ref}:x@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
    return StagingTarget(ref, identify(dsn), dsn, Path("/dev/null"))


def test_a_migrated_database_without_marker_is_not_staging(db):
    state, info = staging_state(db)
    assert state == "unmarked" and info["app_tables"] is True
    with pytest.raises(TargetRefused, match="does not carry the staging marker"):
        verify_staging_connection(db, staging(), expect="marked")
    with pytest.raises(TargetRefused, match="not an empty, new project"):
        verify_staging_connection(db, staging(), expect="empty")
    with pytest.raises(TargetRefused):
        verify_write_target(db, staging())


def test_the_marker_names_exactly_one_project(db):
    write_staging_marker(db, staging())
    assert staging_state(db)[0] == "marked"
    assert verify_staging_connection(db, staging(), expect="marked")["marker_ref"] == STAG_REF
    with pytest.raises(TargetRefused, match="different project"):
        verify_staging_connection(db, staging(OTHER_REF), expect="marked")
    db.execute("alter table internpilot_env.marker drop constraint marker_kind_check")
    db.execute("insert into internpilot_env.marker(kind, project_ref) values ('second', %s)", (OTHER_REF,))
    assert staging_state(db)[0] == "unmarked"                     # two rows: ambiguous, refused
    with pytest.raises(TargetRefused):
        verify_staging_connection(db, staging(), expect="marked")


def test_the_marker_is_not_readable_through_the_api_roles(db):
    write_staging_marker(db, staging())
    for role in ("anon", "authenticated"):
        db.execute("savepoint s")
        db.execute(f"set local role {role}")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("select * from internpilot_env.marker")
        db.execute("rollback to savepoint s")


def test_a_fresh_database_is_empty_and_only_then_accepts_the_baseline(pg_dsn):
    if "127.0.0.1" not in pg_dsn:
        pytest.skip("needs the local throwaway cluster")
    name = "p44_empty_" + uuid.uuid4().hex[:8]
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f"create database {name}")
    try:
        with psycopg.connect(pg_dsn.replace("dbname=internpilot_test", f"dbname={name}"), autocommit=True) as c:
            assert staging_state(c)[0] == "empty"
            verify_staging_connection(c, staging(), expect="empty")
            with pytest.raises(TargetRefused):
                verify_staging_connection(c, staging(), expect="marked")
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(f"drop database {name}")


def test_local_connections_are_confirmed_by_the_server(db, pg_dsn):
    assert_local_connection(db)
    verify_write_target(db, LocalTarget(identify(pg_dsn), pg_dsn))
    with pytest.raises(TargetRefused, match="no verified write target"):
        verify_write_target(db, None)


def test_replay_refuses_a_staging_target_without_marker_before_writing(db):
    before = db.execute("select count(*) from public.job_sources").fetchone()[0]
    with pytest.raises(TargetRefused):
        sync_store(db, Store(), target=staging())
    assert db.execute("select count(*) from public.job_sources").fetchone()[0] == before


def test_replay_still_refuses_remote_servers_by_default():
    class Remote:
        def execute(self, *_a):
            class R:
                def fetchone(self):
                    return ("203.0.113.7/32",)
            return R()

    with pytest.raises(NotLocalDatabase):
        sync_store(Remote(), Store())
    assert issubclass(NotLocalDatabase, TargetRefused)
    assert STAGING_MARKER == "disposable-staging"
