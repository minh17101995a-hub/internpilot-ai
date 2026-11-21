"""P4.4 G-C0: the staging marker bootstrap, its rollback and the baseline preconditions (local throwaway databases).

Each test gets a pristine database (Supabase stub only, 2026 profile unless stated): what the staging project looked
like in the G-B read-only check. The procedures run exactly as `scripts/staging_validate.py` runs them, with a
LocalTarget; the hosted differences (endpoint and TLS checks) are covered in test_p44_targets.py.
"""

from __future__ import annotations

import importlib.util
import json
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest

from internpilot import bootstrap as boot
from internpilot import dbcheck
from internpilot import rehearsal as R
from internpilot.targets import TargetRefused, resolve_local, server_fingerprint, staging_state

REPO = Path(__file__).resolve().parents[3]
LOCAL_REF = "localrehearsal000000"


@contextmanager
def pristine(pg_dsn: str, profile: str = "2026"):
    if "127.0.0.1" not in pg_dsn:
        pytest.skip("needs the local throwaway cluster")
    name = "p44_boot_" + uuid.uuid4().hex[:8]
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(f"create database {name}")
    dsn = pg_dsn.replace("dbname=internpilot_test", f"dbname={name}")
    try:
        with psycopg.connect(dsn, autocommit=True) as c:
            R.apply_stub(c, profile)
        yield dsn
    finally:
        with psycopg.connect(admin, autocommit=True) as a:
            a.execute(f"drop database if exists {name} with (force)")


class Log:
    def __init__(self):
        self.checks: list[tuple[str, bool, str]] = []
        self.lines: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append((name, bool(ok), detail))
        return bool(ok)

    def say(self, msg: str) -> None:
        self.lines.append(msg)

    def failed(self) -> list[str]:
        return [n for n, ok, _ in self.checks if not ok]


def run_bootstrap(dsn: str, *, execute: bool, fp: str | None = None) -> tuple[dict, Log]:
    log = Log()
    with psycopg.connect(dsn, autocommit=False) as c:
        ev = boot.bootstrap(c, resolve_local(dsn), LOCAL_REF, expected_fingerprint=fp or server_fingerprint(c),
                            execute=execute, check=log.check, say=log.say,
                            snapshot=lambda conn: json.loads(json.dumps(dbcheck.catalogue_snapshot(conn), default=str)))
    return ev, log


def run_rollback(dsn: str, bootstrap_id: str, *, execute: bool) -> tuple[dict, Log]:
    log = Log()
    with psycopg.connect(dsn, autocommit=False) as c:
        ev = boot.rollback(c, resolve_local(dsn), LOCAL_REF, bootstrap_id=bootstrap_id,
                           expected_fingerprint=server_fingerprint(c), execute=execute, check=log.check, say=log.say)
    return ev, log


def state(dsn: str) -> tuple[str, dict]:
    with psycopg.connect(dsn, autocommit=True) as c:
        return staging_state(c)


def no_marker(dsn: str) -> bool:
    with psycopg.connect(dsn, autocommit=True) as c:
        return c.execute("select to_regnamespace('internpilot_env') is null").fetchone()[0]


# ---- bootstrap ---------------------------------------------------------------------------------------------------------
def test_the_dry_run_checks_everything_and_cannot_write(pg_dsn):
    with pristine(pg_dsn) as dsn:
        ev, log = run_bootstrap(dsn, execute=False)
        assert log.failed() == [] and ev["committed"] is False and "refused" not in ev
        assert len(ev["prechecks"]) >= 14 and no_marker(dsn) and state(dsn)[0] == "empty"
        # the server's own proof that the dry run wrote nothing
        assert [c[1] for c in ev["dry_run_no_write"]] == [True, True, True] and ev["txid_assigned"] is None
        assert ev["snapshot_digest_before"] == ev["snapshot_digest_after"]
        # the exact statements the execute step would run: the same DDL, revokes and one row with this server's values
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
        planned = ev["planned_sql"]
        assert planned.startswith(boot.MARKER_DDL.strip()) and f"'{LOCAL_REF}'" in planned and f"'{fp}'" in planned
        for who in ("public", "anon", "authenticated", "service_role"):
            assert f"revoke all on schema internpilot_env from {who};" in planned
            assert f"revoke all on table internpilot_env.marker from {who};" in planned
        assert planned.count("insert into") == 1 and "drop" not in planned.lower() and "grant " not in planned.lower()
        with psycopg.connect(dsn, autocommit=False) as c:      # the dry run's transaction is READ ONLY: proven here
            c.read_only = True
            with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                c.execute("create schema internpilot_env")


def test_execute_creates_only_the_marker_and_hides_it_from_the_api_roles(pg_dsn):
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            before = dbcheck.catalogue_snapshot(c)
        ev, log = run_bootstrap(dsn, execute=True)
        assert log.failed() == [] and ev["committed"] is True
        st, info = state(dsn)
        assert st == "marked" and info["marker_ref"] == LOCAL_REF and info["bootstrap_id"] == ev["bootstrap_id"]
        with psycopg.connect(dsn, autocommit=True) as c:
            assert info["marker_fingerprint"] == server_fingerprint(c)
            assert dbcheck.catalogue_snapshot(c) == before                      # nothing in public or storage changed
            objs = {tuple(r) for r in c.execute("select relname, relkind::text from pg_class "
                                                "where relnamespace = 'internpilot_env'::regnamespace").fetchall()}
            assert objs == set(boot.MARKER_OBJECTS)
            for role in ("anon", "authenticated", "service_role"):
                with c.transaction(force_rollback=True):
                    c.execute(f"set local role {role}")
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        c.execute("select * from internpilot_env.marker")


def test_a_second_bootstrap_is_refused_and_changes_nothing(pg_dsn):
    with pristine(pg_dsn) as dsn:
        first, _ = run_bootstrap(dsn, execute=True)
        ev, log = run_bootstrap(dsn, execute=True)
        assert ev["committed"] is False and "no internpilot_env schema (no marker, no earlier bootstrap)" in log.failed()
        assert state(dsn)[1]["bootstrap_id"] == first["bootstrap_id"]


def test_a_different_server_fingerprint_is_refused(pg_dsn):
    with pristine(pg_dsn) as dsn:
        ev, log = run_bootstrap(dsn, execute=True, fp="0" * 64)
        assert ev["committed"] is False and any("server fingerprint" in n for n in log.failed())
        assert no_marker(dsn)


UNEXPECTED = {
    "a table in public": "create table public.leftover(x int)",
    "a function in public": "create function public.f() returns int language sql as 'select 1'",
    "a type in public": "create type public.mood as enum ('ok')",
    "migration history": "create schema supabase_migrations; create table supabase_migrations.schema_migrations"
                         "(version text primary key, statements text[], name text); "
                         "insert into supabase_migrations.schema_migrations values ('20261025000000', '{}', '001_initial')",
    "an earlier marker schema": "create schema internpilot_env",
    "a storage bucket": "insert into storage.buckets(id, name) values ('stray', 'stray')",
    "an auth user": "insert into auth.users(id, email) values (gen_random_uuid(), 'someone@example.test')",
    "a policy": "create policy p on storage.objects for select to authenticated using (true)",
    "an unknown event trigger": "create schema evt; create function evt.f() returns event_trigger language plpgsql as "
                                "$$ begin end $$; create event trigger stray_evt on ddl_command_end execute function evt.f()",
    "a publication of all tables": "create publication everything for all tables",
}


@pytest.mark.parametrize("what", sorted(UNEXPECTED))
def test_any_unexpected_object_refuses_the_bootstrap(pg_dsn, what):
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(UNEXPECTED[what])
        ev, log = run_bootstrap(dsn, execute=True)
        assert ev["committed"] is False and ev["refused"] == "precheck failed" and log.failed(), what
        with psycopg.connect(dsn, autocommit=True) as c:
            assert c.execute("select to_regclass('internpilot_env.marker') is null").fetchone()[0]


def test_legacy_default_privileges_are_not_the_measured_project_and_are_refused(pg_dsn):
    with pristine(pg_dsn, "legacy") as dsn:
        ev, log = run_bootstrap(dsn, execute=True)
        assert ev["committed"] is False and any("default privileges" in n for n in log.failed())


def test_a_failed_post_check_rolls_everything_back(pg_dsn, monkeypatch):
    monkeypatch.setattr(boot, "marker_privilege_checks", lambda conn: [("simulated post-check failure", False, "")])
    with pristine(pg_dsn) as dsn:
        ev, log = run_bootstrap(dsn, execute=True)
        assert ev["committed"] is False and ev["refused"] == "postcheck failed"
        assert no_marker(dsn) and state(dsn)[0] == "empty"


def test_two_bootstraps_never_run_at_once(pg_dsn):
    with pristine(pg_dsn) as dsn, psycopg.connect(dsn, autocommit=False) as holder:
        holder.execute("select pg_advisory_xact_lock(%s)", (boot.ADVISORY_KEY,))
        with pytest.raises(TargetRefused, match="holds the lock"):
            run_bootstrap(dsn, execute=True)
        holder.rollback()
        assert no_marker(dsn)


# ---- rollback ----------------------------------------------------------------------------------------------------------
def test_rollback_removes_exactly_this_bootstraps_marker(pg_dsn):
    with pristine(pg_dsn) as dsn:
        ev, _ = run_bootstrap(dsn, execute=True)
        dry, log = run_rollback(dsn, ev["bootstrap_id"], execute=False)
        assert log.failed() == [] and dry["committed"] is False and state(dsn)[0] == "marked"
        wrong, log = run_rollback(dsn, str(uuid.uuid4()), execute=True)
        assert wrong["committed"] is False and any("bootstrap id" in n for n in log.failed())
        done, log = run_rollback(dsn, ev["bootstrap_id"], execute=True)
        assert log.failed() == [] and done["committed"] is True
        assert state(dsn)[0] == "empty" and no_marker(dsn)
        again, _ = run_bootstrap(dsn, execute=True)                         # a clean project can be bootstrapped again
        assert again["committed"] is True and again["bootstrap_id"] != ev["bootstrap_id"]


@pytest.mark.parametrize("after", ["migration history", "an application table", "an object in the marker schema"])
def test_rollback_is_refused_once_anything_else_was_written(pg_dsn, after):
    with pristine(pg_dsn) as dsn:
        ev, _ = run_bootstrap(dsn, execute=True)
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute({"migration history": UNEXPECTED["migration history"],
                       "an application table": "create table public.app_owner(owner_id uuid primary key)",
                       "an object in the marker schema": "create table internpilot_env.extra(x int)"}[after])
        res, log = run_rollback(dsn, ev["bootstrap_id"], execute=True)
        assert res["committed"] is False and log.failed()
        assert state(dsn)[1].get("bootstrap_id") == ev["bootstrap_id"]       # the marker is still there


# ---- baseline preconditions and post-checks (the CLI push itself is rehearsed in scripts/gc0_rehearsal.py) ------------
def _validator():
    spec = importlib.util.spec_from_file_location("staging_validate_boot", REPO / "scripts" / "staging_validate.py")
    sv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sv)
    return sv


def _apply_like_the_cli(c, files):
    """What `supabase db push` does per file (measured in G-C0): one transaction with the file and its history row."""
    c.execute("create schema if not exists supabase_migrations; create table if not exists "
              "supabase_migrations.schema_migrations(version text primary key, statements text[], name text)")
    for f in files:
        with c.transaction():
            c.execute(f.read_text(encoding="utf-8"))
            version, name = f.name.split("_", 1)
            c.execute("insert into supabase_migrations.schema_migrations values (%s, '{}', %s)", (version, name.removesuffix(".sql")))


def test_baseline_preconditions_need_the_marker_and_an_otherwise_empty_project(pg_dsn):
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
            with pytest.raises(TargetRefused, match="rehearsal marker"):     # no marker: refused before anything
                sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=False)
        run_bootstrap(dsn, execute=True)
        with psycopg.connect(dsn, autocommit=True) as c:
            assert sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=False) == list(dbcheck.APPLIED_MIGRATIONS)
            assert sv.baseline_preconditions(c, resolve_local(dsn), "1" * 64, resume=False) is None   # wrong server
            c.execute("create table public.surprise(x int)")
            assert sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=False) is None


def test_resume_accepts_only_a_recorded_prefix_and_names_the_remaining_files(pg_dsn):
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        run_bootstrap(dsn, execute=True)
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
            files = R.migration_files()
            _apply_like_the_cli(c, files[:3])                                 # a push that stopped after 003
            if R.server_version_num(c) < 170000:
                pytest.skip("the recorded step digests are for PostgreSQL 17")
            assert sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=False) is None   # not a first run
            assert sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=True) == list(dbcheck.APPLIED_MIGRATIONS[3:])
            c.execute("create table public.not_from_a_migration(x int)")     # drift: the state is not a recorded prefix
            assert sv.baseline_preconditions(c, resolve_local(dsn), fp, resume=True) is None


def test_baseline_postchecks_pass_on_the_rehearsed_result_and_catch_drift(pg_dsn, tmp_path):
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        ev, _ = run_bootstrap(dsn, execute=True)
        with psycopg.connect(dsn, autocommit=True) as c:
            if R.server_version_num(c) < 170000:
                pytest.skip("the recorded expectation is for PostgreSQL 17")
            _apply_like_the_cli(c, R.migration_files())
            sv.RESULTS.clear()
            sv.baseline_postchecks(c, resolve_local(dsn), sv.Evidence(tmp_path, "baseline"), ev["bootstrap_id"])
            assert [n for n, ok, _ in sv.RESULTS if not ok] == []
            c.execute("grant select on public.approvals to anon")             # a privilege the rehearsal did not have
            sv.RESULTS.clear()
            sv.baseline_postchecks(c, resolve_local(dsn), sv.Evidence(tmp_path, "baseline"), ev["bootstrap_id"])
            failed = [n for n, ok, _ in sv.RESULTS if not ok]
            assert any("privilege matrix" in n for n in failed) and any("schema inventory" in n for n in failed)
            assert json.loads((tmp_path / "S0_catalogue.json").read_text())   # S0 recorded for the 007 phases


# ---- the command line ---------------------------------------------------------------------------------------------------
def test_the_command_refuses_without_the_expected_fingerprint_or_with_a_misplaced_execute_flag(pg_dsn, tmp_path, capsys):
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        assert sv.main(["--phase", "bootstrap-marker", "--local-dsn", dsn, "--evidence-dir", str(tmp_path)]) == 2
        assert "--expect-server-fingerprint" in capsys.readouterr().out
        fp = "a" * 64
        assert sv.main(["--phase", "connect", "--local-dsn", dsn, "--execute-bootstrap", "--evidence-dir", str(tmp_path)]) == 2
        assert sv.main(["--phase", "rollback-marker", "--local-dsn", dsn, "--expect-server-fingerprint", fp,
                        "--evidence-dir", str(tmp_path)]) == 2                  # no --bootstrap-id
        assert no_marker(dsn)


def test_the_command_refuses_a_fingerprint_that_no_connect_check_recorded(pg_dsn, tmp_path, capsys):
    """The typed fingerprint must equal what the server itself reported in a passing read-only connect check."""
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
        base = ["--local-dsn", dsn, "--evidence-dir", str(tmp_path)]
        assert sv.main(["--phase", "bootstrap-marker", *base, "--expect-server-fingerprint", fp]) == 2   # no connect yet
        assert "no connection was opened" in capsys.readouterr().out
        assert sv.main(["--phase", "connect", *base]) == 0
        assert sv.main(["--phase", "bootstrap-marker", *base, "--expect-server-fingerprint", "e" * 64]) == 2
        assert sv.main(["--phase", "bootstrap-marker", *base, "--expect-server-fingerprint", fp]) == 0
        assert no_marker(dsn)


def test_api_roles_that_inherit_broad_access_refuse_the_bootstrap(pg_dsn):
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("grant pg_read_all_data to anon")          # cluster-wide: undone in finally
        try:
            ev, log = run_bootstrap(dsn, execute=True)
            assert ev["committed"] is False and any(n.startswith("anon inherits nothing") for n in log.failed())
            assert no_marker(dsn)
        finally:
            with psycopg.connect(dsn, autocommit=True) as c:
                c.execute("revoke pg_read_all_data from anon")


def test_the_command_bootstraps_and_rolls_back_a_local_rehearsal(pg_dsn, tmp_path, capsys):
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
        base = ["--local-dsn", dsn, "--evidence-dir", str(tmp_path), "--expect-server-fingerprint", fp]
        assert sv.main(["--phase", "connect", "--local-dsn", dsn, "--evidence-dir", str(tmp_path)]) == 0
        assert sv.main(["--phase", "bootstrap-marker", *base]) == 0 and no_marker(dsn)
        dry = json.loads(sorted(tmp_path.glob("bootstrap-marker_*.json"))[-1].read_text())
        assert dry["txid_assigned"] is None and dry["unchanged_since_connect_check"] is True
        assert sv.main(["--phase", "bootstrap-marker", *base, "--execute-bootstrap"]) == 0
        out = capsys.readouterr().out
        assert "committed: marker created" in out and state(dsn)[0] == "marked"
        done = json.loads(sorted(tmp_path.glob("bootstrap-marker_*.json"))[-1].read_text())
        assert done["changes_after_commit"] == sv.MARKER_ONLY_CHANGE and done["committed"] is True
        assert [c for c in done["results"] if not c["ok"]] == []
        bid = state(dsn)[1]["bootstrap_id"]
        assert sv.main(["--phase", "rollback-marker", *base, "--bootstrap-id", bid, "--execute-rollback"]) == 0
        assert state(dsn)[0] == "empty"
        evidence = sorted(tmp_path.glob("bootstrap-marker_*.json"))
        assert evidence and json.loads(evidence[-1].read_text())["bootstrap_id"] == bid


def test_the_baseline_needs_the_supabase_capabilities_of_the_connecting_role(pg_dsn, monkeypatch):
    """Read-only checks of what 001-006 need on the project (create storage policies, insert buckets, reference
    auth.users, auth.uid(), storage.foldername(), pgcrypto outside public): notes in the bootstrap, blocking before the
    baseline. On Supabase the connecting role is not a superuser, so it is simulated with a plain role."""
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        ev, _ = run_bootstrap(dsn, execute=False)
        assert [c[1] for c in ev["baseline_capabilities"]] == [True] * 5
        with psycopg.connect(dsn, autocommit=True) as c, c.transaction(force_rollback=True):
            c.execute("do $r$ begin create role p44_migrator nologin; exception when duplicate_object then null; end $r$")
            c.execute("grant usage on schema storage, auth to p44_migrator")
            c.execute("grant insert on storage.buckets to p44_migrator")
            c.execute("grant references on auth.users to p44_migrator")
            c.execute("set local role p44_migrator")
            caps = {n: ok for n, ok, _ in boot.baseline_capability_checks(c)}
            assert not caps[boot.STORAGE_POLICY_CHECK] and sum(caps.values()) == 4
            # Supabase's supautils lets a role manage policies on tables it does not own (policy grants)
            c.execute("""set local supautils.policy_grants = '{"p44_migrator": ["storage.objects"]}'""")
            ok, how = boot.storage_policy_capability(c)
            assert ok and "storage.objects listed for p44_migrator" in how and "member of the owner role: False" in how
            c.execute("""set local supautils.policy_grants = '{"p44_migrator": ["auth.users"]}'""")
            assert boot.storage_policy_capability(c)[0] is False
            c.execute("reset supautils.policy_grants")
            c.execute("reset role")
            c.execute("grant postgres to p44_migrator")             # member of the owning role: now it may
            c.execute("set local role p44_migrator")
            assert all(ok for _, ok, _ in boot.baseline_capability_checks(c))
            c.execute("reset role")
        run_bootstrap(dsn, execute=True)
        monkeypatch.setattr(boot, "baseline_capability_checks", lambda conn: [("simulated: no storage policies", False, "")])
        with psycopg.connect(dsn, autocommit=True) as c:
            assert sv.baseline_preconditions(c, resolve_local(dsn), server_fingerprint(c), resume=False) is None


def test_the_post_commit_comparison_catches_any_other_change(pg_dsn, tmp_path, monkeypatch):
    """If anything besides the marker changed while the bootstrap ran, the post-commit comparison fails (the marker
    stays, nothing is undone, and the evidence lists the change)."""
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        with psycopg.connect(dsn, autocommit=True) as c:
            fp = server_fingerprint(c)
        assert sv.main(["--phase", "connect", "--local-dsn", dsn, "--evidence-dir", str(tmp_path)]) == 0
        real = sv.connect_snapshot
        calls = {"n": 0}

        def snapshot_with_a_surprise(conn):
            calls["n"] += 1
            snap = real(conn)
            if calls["n"] == 2:                                # the post-commit snapshot
                snap["roles"] = snap["roles"] + [["surprise_role", False, True, False, False, False, False, False]]
            return snap

        monkeypatch.setattr(sv, "connect_snapshot", snapshot_with_a_surprise)
        rc = sv.main(["--phase", "bootstrap-marker", "--local-dsn", dsn, "--evidence-dir", str(tmp_path),
                      "--expect-server-fingerprint", fp, "--execute-bootstrap"])
        done = json.loads(sorted(tmp_path.glob("bootstrap-marker_*.json"))[-1].read_text())
        assert rc == 1 and "roles" in done["changes_after_commit"] and state(dsn)[0] == "marked"


def test_the_whole_database_changes_of_the_baseline_match_the_derived_expectation(pg_dsn, tmp_path):
    """The connect snapshot before and after 001-006 (applied as the CLI does) differs exactly as
    expected_baseline_changes() derives from the recorded expectation: nothing outside public, the CLI history and the
    three buckets."""
    sv = _validator()
    with pristine(pg_dsn) as dsn:
        run_bootstrap(dsn, execute=True)
        with psycopg.connect(dsn, autocommit=True) as c:
            if R.server_version_num(c) < 170000:
                pytest.skip("the recorded expectation is for PostgreSQL 17")
            before, schemas_before = sv.connect_snapshot(c), sv.schema_acls(c)
            _apply_like_the_cli(c, R.migration_files())
            after, schemas_after = sv.connect_snapshot(c), sv.schema_acls(c)
        assert sv.snapshot_changes(before, after) == sv.expected_baseline_changes(sv.expected_baseline())
        assert {k: v for k, v in schemas_after.items() if k not in schemas_before} == {"supabase_migrations": ""}
        assert all(schemas_after[k] == v for k, v in schemas_before.items())

