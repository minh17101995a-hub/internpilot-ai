"""P4.4 G-A: the database must prove what it is before anything writes to it (local throwaway PostgreSQL only)."""

from __future__ import annotations

import uuid
from pathlib import Path

import psycopg
import pytest

from internpilot.pipeline.db_sync import NotLocalDatabase, sync_store
from internpilot.pipeline.run import Store
from internpilot.privileges import grant_model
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
    db.execute("insert into internpilot_env.marker(kind, project_ref, bootstrap_id, server_fingerprint) "
               "values ('second', %s, gen_random_uuid(), repeat('a', 64))", (OTHER_REF,))
    assert staging_state(db)[0] == "unmarked"                     # two rows: ambiguous, refused
    with pytest.raises(TargetRefused):
        verify_staging_connection(db, staging(), expect="marked")


def test_a_marker_from_another_server_is_refused(db):
    write_staging_marker(db, staging())
    assert verify_staging_connection(db, staging(), expect="marked")["marker_fingerprint"]
    db.execute("update internpilot_env.marker set server_fingerprint = repeat('0', 64)")   # e.g. a copied database
    with pytest.raises(TargetRefused, match="fingerprint does not match"):
        verify_staging_connection(db, staging(), expect="marked")


def test_the_marker_is_not_readable_through_the_api_roles(db):
    write_staging_marker(db, staging())
    for role in ("anon", "authenticated", "service_role"):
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


# ---- G-B: the connection check is read-only on the server's own terms ------------------------------------------------
LOCAL_PW = "Local-Secret-Pw-55"


def _load_validator():
    import importlib.util
    import sys

    path = Path(__file__).resolve().parents[3] / "scripts" / "staging_validate.py"
    spec = importlib.util.spec_from_file_location("staging_validate", path)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules["staging_validate"] = m
    spec.loader.exec_module(m)
    return m


class _FreshDb:
    def __init__(self, pg_dsn: str):
        if "127.0.0.1" not in pg_dsn:
            pytest.skip("needs the local throwaway cluster")
        self.name = "p44_gb_" + uuid.uuid4().hex[:8]
        self.admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
        self.dsn = pg_dsn.replace("dbname=internpilot_test", f"dbname={self.name}")

    def __enter__(self) -> str:
        with psycopg.connect(self.admin, autocommit=True) as c:
            c.execute(f"create database {self.name}")
        return self.dsn

    def __exit__(self, *_exc) -> None:
        with psycopg.connect(self.admin, autocommit=True) as c:
            c.execute(f"drop database {self.name}")


def test_connect_phase_is_one_read_only_transaction_and_changes_nothing(pg_dsn, tmp_path, capsys):
    import json

    sv = _load_validator()
    with _FreshDb(pg_dsn) as dsn:
        rc = sv.main(["--phase", "connect", "--local-dsn", f"{dsn} password={LOCAL_PW}", "--evidence-dir", str(tmp_path)])
        out = capsys.readouterr().out
        assert rc == 0, out
        assert "READ ONLY transaction" in out and "nothing was written" in out and "[FAIL]" not in out
        files = list(tmp_path.glob("connect_*.json"))
        assert len(files) == 1
        text = files[0].read_text(encoding="utf-8")
        ev = json.loads(text)
        assert ev["read_only"] is True and ev["txid_assigned"] is None and ev["failed"] == 0
        assert ev["snapshot_digest_before"] == ev["snapshot_digest_after"] and ev["state"] == "empty"
        assert LOCAL_PW not in out and LOCAL_PW not in text
        with psycopg.connect(dsn, autocommit=True) as c:      # and the database is still empty afterwards
            assert staging_state(c)[0] == "empty"


def test_connect_phase_cannot_write_even_if_its_code_tried(pg_dsn, tmp_path, capsys, monkeypatch):
    sv = _load_validator()

    def sneaky(conn):
        conn.execute("create table public.p44_must_not_exist(x int)")
        return {}

    monkeypatch.setattr(sv, "connect_snapshot", sneaky)
    with _FreshDb(pg_dsn) as dsn:
        rc = sv.main(["--phase", "connect", "--local-dsn", dsn, "--evidence-dir", str(tmp_path)])
        out = capsys.readouterr().out
        assert rc == 1 and "[FAIL] database connection and statements" in out and "read-only transaction" in out
        with psycopg.connect(dsn, autocommit=True) as c:
            assert c.execute("select to_regclass('public.p44_must_not_exist')").fetchone()[0] is None


def test_default_grants_for_new_public_tables_are_reported(db):
    sv = _load_validator()
    rows = [list(r) for r in db.execute(sv.CONNECT_SNAPSHOT_SQL["default_acl"]).fetchall()]
    grants = sv.public_table_defaults(rows)
    if grant_model(db) == "legacy":    # the default stub reproduces the live project's legacy default (ALL)
        assert grants.get("postgres") == ["anon", "authenticated", "service_role"]
    else:                              # 2026 defaults give no SELECT; proposal 009 removes the API roles entirely
        assert grants.get("postgres", []) == []
    assert sv.public_table_defaults([["postgres", "public", "r", "{postgres=arwdDxt/postgres}"]]) == {"postgres": []}
