"""P4.4 G-C3: what each Data API role can actually do, tried statement by statement (internpilot.privprobe), on the
profile the harness built (legacy or 2026 defaults, with or without proposal 009 via INTERNPILOT_AFTER_MIGRATIONS).

- every role's observed privileges equal what the catalogue grants (no inferred right is wrong in either direction)
- after 009 every role can do exactly the 009 matrix and nothing that bypasses row-level security or locks tables
- on the 2026 defaults the exposures are real: TRUNCATE, LOCK, REINDEX, foreign keys and triggers work for API roles
- grants that exist but cannot be used are only the two known service_role leftovers
- the storage upload policies need SELECT on candidate_documents (refused on the 2026 defaults, accepted after 009)
- 009 changes nothing outside public: no other schema, role, membership or default privilege
- every SECURITY DEFINER function pins its search_path and checks its caller (or is service-only by grant)
"""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from conftest import expect_error

from internpilot import dbcheck, privprobe
from internpilot.privileges import grant_model

REPO = Path(__file__).resolve().parents[3]
P009 = REPO / "db" / "proposals" / "009_least_privilege.proposed.sql"
ROLES = ("public", "anon", "authenticated", "service_role")
RISKY = {"INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN"}
# Granted explicitly by 004-006, kept by 009, but unusable without SELECT on the underlying table, which service_role
# only has through the legacy defaults: a security_invoker view and an invoker function. No code path uses them.
SERVICE_LEFTOVERS = {"EXECUTE fact_origin_trust(uuid): permission denied for table evidence_facts",
                     "SELECT on confirmed_prior_applications: permission denied for table prior_opportunities"}
# SECURITY DEFINER functions without a caller check in their body: executable only by service_role (002 revokes
# PUBLIC, anon and authenticated explicitly; 009 keeps it so).
SERVICE_ONLY_DEFINERS = {"enqueue_system_work(uuid,text,jsonb,text)", "log_audit(uuid,text,text,text,uuid,jsonb,text)"}
CALLER_CHECKS = ("require_owner()", "is_owner()", "auth.uid()", "is_service_context()")


@pytest.mark.parametrize("role", ROLES)
def test_what_each_role_can_do_equals_what_the_catalogue_grants(db, role):
    observed = privprobe.probe(db, role)
    assert privprobe.compare(observed, privprobe.declared(db, role)) == []
    assert observed["refusals"] > 0 or role == "service_role" and grant_model(db) == "legacy"


@pytest.mark.parametrize("role", ROLES)
def test_after_009_each_role_can_do_exactly_the_target(db, role):
    if grant_model(db) != "009":
        pytest.skip("proposal 009 is not applied on this profile")
    observed = privprobe.probe(db, role)
    assert privprobe.compare(observed, privprobe.target_009(role, db)) == []
    for rel, privs in observed["tables"].items():
        assert not RISKY & set(privs), f"{role} on {rel}: {privs}"
    assert observed["lock_access_exclusive"] == []
    assert all(v == [] for v in observed["sequences"].values())
    assert observed["schema"] == ["USAGE"]


def test_on_the_2026_defaults_api_roles_really_truncate_lock_reindex_reference_and_trigger(db):
    if grant_model(db) != "2026":
        pytest.skip("only the 2026 defaults without 009")
    for role in ("anon", "authenticated", "service_role"):
        observed = privprobe.probe(db, role)
        assert {"TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN"} <= set(observed["tables"]["jobs"]), role
        assert "SELECT" not in observed["tables"]["jobs"], role
        assert "jobs" in observed["lock_access_exclusive"], role


def test_unusable_grants_are_only_the_known_service_role_leftovers(db):
    found = {r: set(privprobe.probe(db, r)["ineffective"]) for r in ROLES}
    model = grant_model(db)
    if model == "legacy":
        assert all(not v for v in found.values()), found
        return
    assert found["service_role"] == SERVICE_LEFTOVERS
    assert not found["public"] and not found["anon"]
    # on the 2026 defaults the browser role cannot use fact_origin_trust() either (no SELECT on evidence_facts); 009 fixes it
    assert found["authenticated"] == ({"EXECUTE fact_origin_trust(uuid): permission denied for table evidence_facts"}
                                      if model == "2026" else set())


def test_storage_upload_policies_need_select_on_candidate_documents(actors):
    c, model = actors.conn, grant_model(actors.conn)
    actors.as_user(actors.A)
    _doc, key = c.execute("select * from public.register_candidate_document('original_cv','application/pdf',2048,'probe')").fetchone()
    upload = "insert into storage.objects(bucket_id, name, owner) values ('candidate-originals', %s, %s)"
    if model == "2026":
        expect_error(c, upload, (key, actors.A), contains="permission denied for table candidate_documents")
        return
    c.execute("savepoint up")
    c.execute(upload, (key, actors.A))
    c.execute("rollback to savepoint up")
    actors.as_user(actors.B)       # a stranger cannot put bytes under the owner's key or in the owner's folder
    expect_error(c, upload, (key, actors.B), contains="row-level security")
    actors.as_user(None)
    expect_error(c, upload, (key, actors.A), contains="row-level security" if model == "legacy" else "")


def test_009_changes_nothing_outside_public_and_only_privileges_inside(db):
    if grant_model(db) == "009":
        pytest.skip("009 already applied by the harness")
    outside, catalogue = privprobe.outside_snapshot(db), dbcheck.catalogue_snapshot(db)
    db.execute(P009.read_text())                      # inside the test's transaction; rolled back by the fixture
    assert grant_model(db) == "009"
    assert privprobe.snapshot_differences(outside, privprobe.outside_snapshot(db)) == []
    grants = ("table_grants", "column_grants", "function_grants")
    after = dbcheck.catalogue_snapshot(db)
    assert {k: v for k, v in catalogue.items() if k not in grants} == {k: v for k, v in after.items() if k not in grants}


def test_security_definer_functions_pin_search_path_and_check_the_caller(db):
    owner = db.execute("select pg_get_userbyid(relowner) from pg_class where oid = 'public.app_owner'::regclass").fetchone()[0]
    rows = db.execute("""select p.oid::regprocedure::text, coalesce(array_to_string(p.proconfig, ','), ''), p.prosrc,
                                pg_get_userbyid(p.proowner) from pg_proc p
                          where p.pronamespace = 'public'::regnamespace and p.prosecdef""").fetchall()
    assert len(rows) >= 25
    for sig, config, src, fowner in rows:
        assert config == "search_path=public, pg_temp", f"{sig}: {config!r}"
        assert fowner == owner, sig
        if sig in SERVICE_ONLY_DEFINERS:
            for role in ("public", "anon", "authenticated"):
                assert not db.execute("select has_function_privilege(%s, %s, 'execute')", (role, f"public.{sig}")).fetchone()[0], (sig, role)
        else:
            assert any(g in src for g in CALLER_CHECKS), f"{sig} has no caller check"


def test_the_accepted_anon_exception_reveals_nothing(actors):
    actors.as_user(None)
    assert actors.conn.execute("select public.is_owner()").fetchone()[0] is False
    with pytest.raises(psycopg.Error):
        actors.conn.execute("select public.require_owner()")
