"""P4.4 G-C0 privilege review: the grants 001-006 produce on each kind of project, and proposal 009.

Every test builds its own throwaway database on the local cluster with an explicit default-privilege profile
(`legacy` = the live project, `2026` = the staging project), so the results do not depend on how the shared harness
database was configured. Local only.
"""

from __future__ import annotations

import json
import re
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest

from internpilot import privileges as P
from internpilot import rehearsal as R

REPO = Path(__file__).resolve().parents[3]
P009 = REPO / "db" / "proposals" / "009_least_privilege.proposed.sql"
R009 = REPO / "db" / "proposals" / "009_rollback.proposed.sql"
API_ROLES = ("anon", "authenticated", "service_role")


@contextmanager
def fresh(pg_dsn: str, profile: str, *, with_009: bool = False):
    """A new database on the local throwaway cluster: Supabase stub in `profile`, 001-006 one file per transaction."""
    if "127.0.0.1" not in pg_dsn:
        pytest.skip("needs the local throwaway cluster")
    name = "p44_priv_" + uuid.uuid4().hex[:8]
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(f"create database {name}")
    try:
        with psycopg.connect(pg_dsn.replace("dbname=internpilot_test", f"dbname={name}"), autocommit=True) as c:
            R.apply_stub(c, profile)
            R.apply_migrations(c, R.migration_files())
            if with_009:
                c.execute(P009.read_text(encoding="utf-8"))
            yield c
    finally:
        with psycopg.connect(admin, autocommit=True) as a:
            a.execute(f"drop database if exists {name} with (force)")


def _major(c) -> int:
    return R.server_version_num(c) // 10000


# ---- what 001-006 produce on each kind of project --------------------------------------------------------------------
def test_on_a_2026_project_the_baseline_gives_the_browser_no_read_access_but_truncate(pg_dsn):
    with fresh(pg_dsn, "2026") as c:
        m = P.matrix(c)
        assert P.grant_model(c) == "2026"
        for t in ("jobs", "evidence_facts", "candidate_profiles", "app_owner", "work_items"):
            assert "SELECT" not in m["tables"][t]["authenticated"]          # the web app could not read its data
            assert "TRUNCATE" in m["tables"][t]["authenticated"]            # ...but the role may empty the table
        assert all(not v for s in m["sequences"].values() for k, v in s.items())   # sequences: owner only


def test_on_a_legacy_project_the_baseline_gives_anon_every_table_privilege(pg_dsn):
    with fresh(pg_dsn, "legacy") as c:
        m = P.matrix(c)
        assert P.grant_model(c) == "legacy"
        assert {"SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"} <= set(m["tables"]["jobs"]["anon"])
        assert {"USAGE", "SELECT", "UPDATE"} <= set(m["sequences"]["audit_events_id_seq"]["anon"])


def test_rls_does_not_stop_truncate(pg_dsn):
    """Row-level security filters SELECT/INSERT/UPDATE/DELETE only: with the TRUNCATE privilege a stranger (any
    signed-in user, not the owner) empties an owner-only table. True on both kinds of project before 009."""
    for profile in ("legacy", "2026"):
        with fresh(pg_dsn, profile) as c, c.transaction(force_rollback=True):
            c.execute("insert into auth.users(id, email) values (%s, 'stranger@example.test')", (uuid.uuid4(),))
            c.execute("set local role authenticated")
            c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(uuid.uuid4()),))
            c.execute("truncate public.notifications")                      # no error: RLS is not consulted
            c.execute("reset role")


def test_the_recorded_baseline_expectation_is_current(pg_dsn):
    """agents/src/internpilot/data/baseline_001_006_2026.json is what G-C2 compares the staging project against."""
    recorded = json.loads(R.EXPECTED_BASELINE.read_text(encoding="utf-8"))
    if "127.0.0.1" not in pg_dsn:
        pytest.skip("needs the local throwaway cluster")
    name = "p44_exp_" + uuid.uuid4().hex[:8]
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as a:
        a.execute(f"create database {name}")
    try:
        with psycopg.connect(pg_dsn.replace("dbname=internpilot_test", f"dbname={name}"), autocommit=True) as c:
            now = R.expected_baseline(c)
            major = _major(c)
    finally:
        with psycopg.connect(admin, autocommit=True) as a:
            a.execute(f"drop database if exists {name} with (force)")
    assert recorded["server_major"] == 17 and recorded["migrations"] == now["migrations"]
    if major < 17:
        pytest.skip("the recorded expectation is for PostgreSQL 17 (the staging project); only the names are checked on 16")
    for key in ("catalogue", "privileges", "acl", "steps"):
        assert now[key] == recorded[key], f"{key} changed: regenerate with scripts/gc0_rehearsal.py --write-expected"


# ---- proposal 009 ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("profile", ["legacy", "2026"])
def test_009_gives_exactly_the_target_matrix_on_both_kinds_of_project(pg_dsn, profile):
    with fresh(pg_dsn, profile, with_009=True) as c:
        m = P.matrix(c)
        assert P.audit(m, P.TARGET_009) == []
        assert P.exposures(m) == list(P.ACCEPTED_EXPOSURES_009)
        assert P.grant_model(c) == "009"
        defaults = c.execute("""select coalesce(string_agg(x.privilege_type, ','), '')
                                  from pg_default_acl d cross join lateral aclexplode(d.defaclacl) x
                                 where d.defaclnamespace = 'public'::regnamespace
                                   and x.grantee in (select oid from pg_roles where rolname = any(%s))""",
                             (list(API_ROLES),)).fetchone()[0]
        assert defaults == ""                                                 # new tables start with nothing


def test_009_converges_both_kinds_of_project_to_the_same_grants(pg_dsn):
    with fresh(pg_dsn, "legacy", with_009=True) as a:
        legacy = [r for r in P.acl_snapshot(a) if not r[0].startswith("default:")]
    with fresh(pg_dsn, "2026", with_009=True) as b:
        modern = [r for r in P.acl_snapshot(b) if not r[0].startswith("default:")]
    assert legacy == modern


def test_009_is_rerunnable_and_changes_nothing_else(pg_dsn):
    with fresh(pg_dsn, "2026") as c:
        from internpilot import dbcheck

        before = dbcheck.catalogue_snapshot(c)
        c.execute(P009.read_text(encoding="utf-8"))
        once = P.acl_snapshot(c)
        c.execute(P009.read_text(encoding="utf-8"))
        assert P.acl_snapshot(c) == once
        after = dbcheck.catalogue_snapshot(c)
        changed = {k for k in before if before[k] != after[k]}
        assert changed <= {"table_grants", "column_grants", "function_grants"}      # privileges only


def test_009_holds_only_privilege_statements():
    body = re.sub(r"\$(\w*)\$.*?\$\1\$", "$$", P009.read_text(encoding="utf-8"), flags=re.S)
    body = "\n".join(ln.split("--")[0] for ln in body.splitlines())          # comments may contain ';'
    stmts = [re.sub(r"\s+", " ", s).strip().lower() for s in body.split(";")]
    stmts = [s for s in stmts if s]
    allowed = re.compile(r"^(do \$\$|revoke all on (table|sequence|function) |grant (select|insert|update|execute)\b|"
                         r"alter default privileges for role postgres in schema public revoke all on )")
    assert stmts and [s for s in stmts if not allowed.match(s)] == []
    assert not re.search(r"\b(auth|storage|realtime|extensions|vault|graphql)\.", body)   # Supabase schemas untouched


def test_009_rollback_file_is_current_and_restores_the_staging_grants_exactly(pg_dsn):
    with fresh(pg_dsn, "2026") as c:
        if _major(c) < 17:
            pytest.skip("the rollback file is generated for PostgreSQL 17 (MAINTAIN)")
        before = P.acl_snapshot(c)
        c.execute(P009.read_text(encoding="utf-8"))
        after = P.acl_snapshot(c)
        assert P.render_rollback_009(before, after) == R009.read_text(encoding="utf-8"), \
            "stale: regenerate with scripts/gc0_rehearsal.py --write-expected"
        c.execute(R009.read_text(encoding="utf-8"))
        assert P.acl_snapshot(c) == before
        assert P.grant_model(c) == "2026"


def test_a_generated_restore_returns_a_legacy_project_to_its_exact_grants(pg_dsn):
    with fresh(pg_dsn, "legacy") as c:
        before = P.acl_snapshot(c)
        c.execute(P009.read_text(encoding="utf-8"))
        c.execute(P.acl_restore_sql(before, P.acl_snapshot(c)))
        assert P.acl_snapshot(c) == before


def test_after_009_no_api_role_can_truncate_or_write_any_baseline_table(pg_dsn):
    with fresh(pg_dsn, "2026", with_009=True) as c:
        for role in API_ROLES:
            for t in P.BASELINE_RELATIONS:
                if t == "confirmed_prior_applications":
                    continue                                                  # a view: TRUNCATE does not apply
                with c.transaction(force_rollback=True):
                    c.execute(psycopg.sql.SQL("set local role {}").format(psycopg.sql.Identifier(role)))
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        c.execute(psycopg.sql.SQL("truncate public.{}").format(psycopg.sql.Identifier(t)))
            with c.transaction(force_rollback=True):
                c.execute(psycopg.sql.SQL("set local role {}").format(psycopg.sql.Identifier(role)))
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    c.execute("delete from public.evidence_facts")


def test_after_009_the_web_app_statements_still_work(pg_dsn):
    """The browser's own PostgREST statements (apps/web/src/lib/db), as the signed-in owner, on a 009 database."""
    with fresh(pg_dsn, "2026", with_009=True) as c, c.transaction(force_rollback=True):
        owner = uuid.uuid4()
        c.execute("insert into auth.users(id, email) values (%s, 'owner@example.test')", (owner,))
        c.execute("insert into public.app_owner(owner_id) values (%s)", (owner,))
        c.execute("set local role authenticated")
        c.execute("select set_config('request.jwt.claim.sub', %s, true)", (str(owner),))
        for t in P.WEB_READ_TABLES + ("prior_opportunities", "prior_opportunity_events", "evidence_fact_reviews"):
            c.execute(psycopg.sql.SQL("select * from public.{} limit 1").format(psycopg.sql.Identifier(t)))
        c.execute("select count(*) from public.confirmed_prior_applications")
        c.execute("select j.id, s.provider, s.site_token from public.jobs j left join public.job_sources s on s.id = j.source_id")
        pid = c.execute("select public.create_profile_version('{}'::jsonb)").fetchone()[0]
        row = c.execute("insert into public.evidence_facts(owner_id, profile_id, category, claim, source_ref) "
                        "values (%s, %s, 'skill', 'x', 'cv') returning *", (owner, pid)).fetchone()
        fid = row[0]
        assert c.execute("update public.evidence_facts set category = 'skill', claim = 'y', source_ref = 'cv' "
                         "where id = %s returning id", (fid,)).fetchone()[0] == fid
        web_rpcs = ("create_profile_version(jsonb)", "enqueue_work_item(text,jsonb,text)", "link_fact_document(uuid,uuid)",
                    "link_prior_opportunity(uuid,text,text,text,uuid,uuid)", "log_owner_event(text,text,uuid,jsonb)",
                    "mark_candidate_document_uploaded(uuid,text)", "record_prior_submission(uuid,date,uuid,text)",
                    "register_candidate_document(text,text,integer,text)", "review_fact(uuid,text,uuid,text,text,jsonb)",
                    "set_prior_not_submitted(uuid,text)", "set_prior_progress(uuid,text,date,text)",
                    "set_profile_eligibility(text,text,date,date,boolean,text)", "upsert_job_source(text,text,boolean,jsonb)",
                    "verify_fact(uuid,boolean)")
        for f in web_rpcs:
            assert c.execute("select has_function_privilege('authenticated', %s, 'EXECUTE')", ("public." + f,)).fetchone()[0], f


def test_009_refuses_a_database_that_is_not_the_001_006_schema(pg_dsn):
    with fresh(pg_dsn, "2026") as c:
        c.execute("alter table public.notifications rename to notifications_elsewhere")
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="PRECONDITION: relations missing"):
            c.execute(P009.read_text(encoding="utf-8"))


def test_009_refuses_when_an_api_role_inherits_privileges_from_another_role(pg_dsn):
    """Its self-check measures effective privileges: membership in a role such as pg_read_all_data is caught."""
    with fresh(pg_dsn, "2026") as c, c.transaction(force_rollback=True):
        c.execute("grant pg_read_all_data to authenticated")
        with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState, match="POSTCHECK"):
            c.execute(P009.read_text(encoding="utf-8"))


def test_grant_snapshots_ignore_default_privileges_of_other_roles(pg_dsn):
    """Supabase's supabase_admin has default privileges in public for its own objects; they are not the migrations'
    to snapshot or restore (postgres could not alter them), so acl_snapshot() covers postgres's defaults only."""
    with fresh(pg_dsn, "2026") as c, c.transaction(force_rollback=True):
        before = P.acl_snapshot(c)
        c.execute("do $r$ begin create role p44_other_admin nologin; exception when duplicate_object then null; end $r$")
        c.execute("alter default privileges for role p44_other_admin in schema public grant all on tables to anon")
        assert P.acl_snapshot(c) == before
        wider = P.acl_snapshot(c, default_roles=("postgres", "p44_other_admin"))
        assert any(r[0] == "default:r" and r[1] == "p44_other_admin" for r in wider)
        c.execute("alter default privileges for role p44_other_admin in schema public revoke all on tables from anon")
        c.execute("drop role p44_other_admin")
