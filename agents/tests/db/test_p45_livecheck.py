"""P4.5 (docs/v2/31): the read-only checks the live tool needs and the staging validator never did, on the local
throwaway database and on the profile the harness built (the default profile is the older one, the live project's as
the reports describe it). Every test runs in its own transaction, rolled back by the fixture.

- who owns what, and an object of another owner is a finding
- what 009 leaves of the default privileges equals what the database holds after 009, on every profile
- a rollback of 009 generated from the grants as they are brings them back exactly, on every profile
- a quiet system, the data record, the documents and stored files, the triggers on the storage tables
- the database proves it is a live one: no staging marker, one owner row, a migration history
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import psycopg
import pytest

from internpilot import dbcheck, livecheck, privileges, release
from internpilot import live_target as lt
from internpilot.targets import TargetRefused, server_fingerprint

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import live_rollout as lr
import staging_validate as sv

PROPOSAL_009 = REPO / "db" / "proposals" / "009_least_privilege.proposed.sql"


def canonical(rows) -> list[tuple]:
    return sorted((r[0], r[1], r[2], tuple(sorted(str(r[3]).strip("{}").split(",")))) for r in rows)


# ---- ownership ---------------------------------------------------------------------------------------------------------
def test_every_object_has_one_owner_and_a_foreign_one_is_found(db):
    me = db.execute("select current_user").fetchone()[0]
    owners = livecheck.object_owners(db)
    kinds = {k for k, _, _ in owners}
    assert {"relation r", "relation v", "relation S", "function"} <= kinds and len(owners) >= 22 + 3 + 44
    assert livecheck.not_owned_by(owners, me) == []
    db.execute("create role p45_other nologin")
    db.execute("create table public.p45_foreign (i int)")
    db.execute("alter table public.p45_foreign owner to p45_other")
    assert livecheck.not_owned_by(livecheck.object_owners(db), me) == ["relation r p45_foreign (p45_other)"]
    facts = livecheck.role_facts(db)
    assert facts["current_user"] == me and set(facts["may_set_role"]) == set(livecheck.API_ROLES)


def test_an_unreadable_table_is_counted_as_unknown_not_as_a_crash(db):
    everything = livecheck.table_rows(db)                                  # as the owner: every table can be counted
    assert len(everything) >= 21 and all(isinstance(n, int) for n in everything.values())
    db.execute("create role p45_reader nologin")
    db.execute("grant usage on schema public to p45_reader")
    db.execute("grant select on public.jobs to p45_reader")
    db.execute("set local role p45_reader")
    rows = livecheck.table_rows(db)
    assert rows["jobs"] == everything["jobs"] and rows["candidate_profiles"] is None    # no privilege there: unknown, and the run goes on
    assert [t for t, n in rows.items() if n is not None] == ["jobs"]
    db.execute("reset role")
    assert livecheck.table_rows(db) == everything


# ---- proposal 009 on whatever the project's defaults are -------------------------------------------------------------
def test_what_009_leaves_of_the_default_privileges_is_computed_correctly_on_this_profile(db):
    before = [list(r) for r in sv.live_default_acl(db)]
    dbcheck.apply_sql(db, PROPOSAL_009)
    after = [list(r) for r in sv.live_default_acl(db)]
    assert sorted(after) == livecheck.default_acl_after_009(before)
    assert not [i for r in after if r[:2] == ["postgres", "public"] for i in livecheck.acl_items(r[3]) if i[0] in livecheck.API_ROLES]
    plan = livecheck.plan_009(privileges.acl_snapshot(db), privileges.acl_snapshot(db))
    assert plan["revoked"] == [] and plan["granted"] == [] and plan["before"] == plan["after"] == plan["unchanged"]


def test_a_rollback_generated_from_the_grants_as_they_are_restores_them_exactly(db):
    before_acl = privileges.acl_snapshot(db)
    before_defaults = canonical(sv.live_default_acl(db))
    probes = livecheck.sentinels(db)
    model = privileges.grant_model(db)
    with db.transaction():
        dbcheck.apply_sql(db, PROPOSAL_009)
    after_acl = privileges.acl_snapshot(db)
    assert privileges.grant_model(db) == "009" and privileges.audit(privileges.matrix(db), privileges.TARGET_009) == []
    text = livecheck.rollback_009_sql(before_acl, after_acl, probes)
    with db.transaction():
        db.execute(text)
    assert sorted(map(tuple, privileges.acl_snapshot(db))) == sorted(map(tuple, before_acl))
    assert canonical(sv.live_default_acl(db)) == before_defaults
    assert livecheck.sentinels(db) == probes and privileges.grant_model(db) == model
    with db.transaction():                                                # a second run changes nothing
        db.execute(text)
    assert sorted(map(tuple, privileges.acl_snapshot(db))) == sorted(map(tuple, before_acl))


def test_the_committed_rollback_of_009_would_leave_the_wrong_grants_on_an_older_project(db):
    """Why the live project needs its own rollback. The committed file restores the 2026 baseline of a new project. On
    a project with the older grants it does NOT refuse: its closing check only looks at the result. It would leave
    grants that are neither those before 009 nor 009's: the browser role could not read and could truncate. The live
    tool therefore never stages it (test_a_revert_stages_every_applied_file_and_then_its_own)."""
    if privileges.grant_model(db) != "legacy":
        pytest.skip("this profile is not the older one")
    if int(db.execute("show server_version_num").fetchone()[0]) < 170000:
        pytest.skip("the committed rollback names MAINTAIN, a privilege PostgreSQL 17 introduced; the live project runs 17")
    before = sorted(map(tuple, privileges.acl_snapshot(db)))
    with db.transaction():
        dbcheck.apply_sql(db, PROPOSAL_009)
    with db.transaction():
        dbcheck.apply_sql(db, REPO / "db" / "proposals" / "009_rollback.proposed.sql")
    assert privileges.grant_model(db) == "2026"
    assert sorted(map(tuple, privileges.acl_snapshot(db))) != before
    assert release.entry("009_rollback").sha256 != "" and lr.ROLLBACK_009_NAME != release.entry("009_rollback").name


# ---- a quiet system and the data record --------------------------------------------------------------------------------
def test_quiet_means_no_queued_work_and_no_live_source(db, actors):
    assert all(ok for _, ok, _ in livecheck.quiet_checks(db))
    actors.as_user(actors.A)
    db.execute("select public.enqueue_work_item('scan_manual', '{}'::jsonb, 'scan_manual:p45')")
    db.execute("select public.upsert_job_source('greenhouse', 'examplecorp', true, '{}'::jsonb)")
    actors.as_superuser()
    got = {n: ok for n, ok, _ in livecheck.quiet_checks(db)}
    assert got == {"quiet: no queued or leased work item": False, "quiet: no worker database session is open": True,
                   "quiet: no live source is enabled": False}
    assert isinstance(livecheck.sessions(db), list)


def test_the_data_record_holds_counts_and_digests_and_shows_what_moved(db, actors):
    users = db.execute("select count(*)::int from auth.users").fetchone()[0]       # the two of this test, and any another test left
    before = livecheck.data_record(db)
    assert set(before) == {"records", "rows", "auth_users", "storage_objects"} and before["auth_users"] == [[users]] and users >= 2
    assert before["records"]["app_owner"][0] == 1 and len(before["records"]["app_owner"][1]) == 32
    assert "a@example.test" not in str(before) and str(actors.A) not in str(before)     # no value leaves the database
    assert livecheck.data_differences(before, livecheck.data_record(db)) == []
    actors.as_user(actors.A)
    db.execute("select public.create_profile_version('{\"tracks\":[\"Synthetic\"]}'::jsonb)")
    actors.as_superuser()
    moved = livecheck.data_differences(before, livecheck.data_record(db))
    n = before["rows"]["candidate_profiles"]
    assert "records of candidate_profiles changed" in moved and f"row count of candidate_profiles: {n} -> {n + 1}" in moved
    assert not any("candidate_profiles" in m or "audit_events" in m for m in livecheck.data_differences(
        before, livecheck.data_record(db), ignore_tables=("candidate_profiles", "audit_events")))
    db.execute("insert into auth.users(id, email) values (gen_random_uuid(), 'c@example.test')")
    assert "Auth users changed" in livecheck.data_differences(before, livecheck.data_record(db))


def test_documents_and_stored_files_are_read_by_count_only(db, actors):
    actors.as_user(actors.A)
    docs = [db.execute("select * from public.register_candidate_document('original_cv', 'application/pdf', 2048, %s)", (label,)).fetchone()
            for label in ("one", "two", "three")]
    actors.as_superuser()            # the stored-object records as the table owner: the upload policy is not under test here
    for doc in docs[:2]:
        db.execute("insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s)", (doc[1], actors.A))
    actors.as_user(actors.A)
    db.execute("select public.mark_candidate_document_uploaded(%s, %s)", (docs[0][0], "ab" * 32))
    actors.as_superuser()
    got = livecheck.documents(db)
    rows = {(r["bucket"], r["status"]): r for r in got["by_bucket_and_status"]}
    assert rows[("candidate-originals", "uploaded")] | {} == {"bucket": "candidate-originals", "status": "uploaded", "documents": 1,
                                                             "with_stored_file": 1, "with_sha256_and_size": 1}
    assert rows[("candidate-originals", "pending")]["documents"] == 2 and rows[("candidate-originals", "pending")]["with_stored_file"] == 1
    assert got["stored_files_the_008_policy_would_cover"] == 1 and got["stored_objects_without_document"] == []
    assert str(docs[0][1]) not in str(got)                                 # no storage key in the record
    files = livecheck.stored_files(db)
    assert files["buckets"] == {"candidate-originals": {"objects": 2}} and "no metadata column" in files["metadata"]
    db.execute("alter table storage.objects add column metadata jsonb")    # as Supabase's table has it
    db.execute("update storage.objects set metadata = '{\"size\": 2048, \"mimetype\": \"application/pdf\"}'::jsonb")
    db.execute("insert into storage.objects(bucket_id, name, owner, metadata) values "
               "('candidate-originals', 'x/big.png', %s, '{\"size\": 10485761, \"mimetype\": \"image/png\"}'::jsonb), "
               "('candidate-originals', 'x/unknown.bin', %s, null)", (actors.A, actors.A))
    files = livecheck.stored_files(db)
    assert files["buckets"]["candidate-originals"] == {"objects": 4, "without_size": 1, "largest_bytes": 10485761,
                                                       "over_limit": 1, "type_outside_list": 1}
    assert livecheck.documents(db)["stored_objects_without_document"] == [["candidate-originals", 2]]


def test_the_triggers_on_the_storage_tables_are_listed_with_what_an_update_of_the_limits_fires(db):
    assert livecheck.storage_triggers(db) == []                               # the local stand-in has none
    db.execute("create function storage.p45_noop() returns trigger language plpgsql as $f$ begin return new; end $f$")
    db.execute("create trigger p45_name before update of name on storage.buckets for each row execute function storage.p45_noop()")
    db.execute("create trigger p45_any before update on storage.buckets for each row execute function storage.p45_noop()")
    db.execute("create trigger p45_limit after update of file_size_limit on storage.buckets for each row execute function storage.p45_noop()")
    db.execute("create trigger p45_off before update on storage.buckets for each row execute function storage.p45_noop()")
    db.execute("alter table storage.buckets disable trigger p45_off")
    db.execute("create trigger p45_insert before insert on storage.objects for each row execute function storage.p45_noop()")
    got = {t["name"]: t for t in livecheck.storage_triggers(db)}
    assert set(got) == {"p45_name", "p45_any", "p45_limit", "p45_off", "p45_insert"}
    assert got["p45_name"] | {"definition": "", "function_md5": ""} == {
        "table": "buckets", "name": "p45_name", "enabled": "O", "events": ["UPDATE"], "timing": "BEFORE", "level": "ROW",
        "columns": ["name"], "function": "storage.p45_noop()", "function_md5": "", "definition": ""}
    assert got["p45_limit"]["timing"] == "AFTER" and got["p45_insert"]["events"] == ["INSERT"] and got["p45_off"]["enabled"] == "D"
    assert "UPDATE OF name" in got["p45_name"]["definition"] and len(got["p45_name"]["function_md5"]) == 32
    fired = livecheck.update_triggers_on(got.values(), "buckets", livecheck.LIMIT_COLUMNS)
    assert sorted(fired) == ["p45_any (any column)", "p45_limit"]             # not the name trigger, not the disabled one
    facts = livecheck.storage_facts(db)
    assert facts["tables"]["objects"]["row_level_security"] is True and "file_size_limit" in facts["tables"]["buckets"]["columns"]


# ---- structure against a recorded state ------------------------------------------------------------------------------
def test_a_recorded_state_shows_any_change_in_structure_and_none_in_data(db, actors):
    first = lr.capture_state(db)
    assert set(first) == set(livecheck.STATE_PARTS) and "storage_objects" not in first["whole"] and "auth_users" not in first["whole"]
    actors.as_user(actors.A)
    db.execute("select public.create_profile_version('{\"tracks\":[\"Synthetic\"]}'::jsonb)")   # data only
    actors.as_superuser()
    assert livecheck.state_differences(first, lr.capture_state(db)) == []
    db.execute("create table public.p45_drift (i int)")
    diffs = livecheck.state_differences(first, lr.capture_state(db))
    assert any("p45_drift" in d for d in diffs) and {d.split(":")[0] for d in diffs} >= {"catalogue", "owners"}
    assert lr.baseline_differences(first["catalogue"]) == [] and lr.baseline_differences(lr.capture_state(db)["catalogue"])
    db.execute("drop table public.p45_drift")
    db.execute("grant truncate on public.audit_events to anon")
    assert any(d.startswith("acl:") for d in livecheck.state_differences(first, lr.capture_state(db)))


# ---- the database proves it is the live one ----------------------------------------------------------------------------
def test_a_live_database_has_no_staging_marker_one_owner_row_and_a_history(db, actors):
    def refused() -> str:
        with pytest.raises(TargetRefused) as e:
            lt.verify_live_connection(db, expected_fingerprint=None)
        return str(e.value)

    assert "no migration history" in refused()                               # the harness applies the files without a history
    db.execute("create schema if not exists supabase_migrations")
    db.execute("create table supabase_migrations.schema_migrations (version text primary key, statements text[], name text)")
    assert "no migration history" in refused()
    db.execute("insert into supabase_migrations.schema_migrations(version, name) values ('20261025000000', '001_initial')")
    info = lt.verify_live_connection(db, expected_fingerprint=None)
    fp = server_fingerprint(db)
    assert info["app_owner_rows"] == 1 and info["marker_schema"] is False and info["server_fingerprint"] == fp and len(fp) == 64
    assert lt.verify_live_connection(db, expected_fingerprint=fp.upper())["history_rows"] == 1
    with pytest.raises(TargetRefused, match="not the one the owner's approval binds"):
        lt.verify_live_connection(db, expected_fingerprint="0" * 64)
    db.execute("create schema internpilot_env")                               # the staging marker's schema
    assert "staging marker" in refused()
    db.execute("drop schema internpilot_env")
    db.execute("delete from public.app_owner")
    assert "exactly one app_owner row" in refused()


# ---- right before a push (the interim review, point 2) ---------------------------------------------------------------
def test_right_before_a_push_a_lasting_writing_transaction_or_a_lock_on_a_table_refuses_it(db, pg_dsn):
    def failing(checks):
        return [n.split(":")[0] for n, ok, _ in checks if not ok]

    assert failing(lr.push_preconditions(db)) == []
    busy = "no other session of this role is running a statement or sits in an open transaction (nothing left by an earlier push)"
    with psycopg.connect(pg_dsn) as other:                       # the same role as the tool's: also counts as busy
        other.execute("select pg_current_xact_id()")             # a writing transaction that touches no table at all
        writing = f"no other session has had a writing transaction open for more than {lr.OPEN_TRANSACTION_S} s"
        assert failing(lr.push_preconditions(db)) == [writing, busy.split(":")[0]]
        other.rollback()
        other.execute("lock table public.jobs in access share mode")           # a reader of a table 007 changes
        checks = lr.push_preconditions(db)
        lock = "no other session holds or awaits a lock on a table in public or on storage.objects or storage.buckets"
        assert failing(checks) == [lock, busy.split(":")[0]]
        assert "public.jobs AccessShareLock" in next(d for n, ok, d in checks if n == lock)
        other.rollback()
    assert failing(lr.push_preconditions(db)) == []


def test_a_busy_session_of_the_same_role_refuses_a_push_and_keeps_an_outcome_from_being_settled(db, pg_dsn):
    assert lr.busy_sessions(db) == [] and lr.settle(db, 0) == []
    with psycopg.connect(pg_dsn) as other:                    # the same role, in an open transaction (as a push left behind)
        other.execute("select 1 from public.jobs limit 1")
        busy = lr.busy_sessions(db)
        assert len(busy) == 1 and busy[0][0] == other.info.backend_pid and busy[0][1] == "idle in transaction"
        failing = [n for n, ok, _ in lr.push_preconditions(db) if not ok]
        assert ("no other session of this role is running a statement or sits in an open transaction (nothing left by an "
                "earlier push)") in failing
        started = time.monotonic()
        assert lr.settle(db, 1.2) and time.monotonic() - started >= 1                 # still busy after waiting
        other.rollback()
    assert lr.settle(db, 5) == []
