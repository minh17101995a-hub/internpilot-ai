"""P4.4 G-D: what the staging validator will check after proposal 007, exercised on the local throwaway database first.

007 is applied inside the test's own transaction (rolled back by the fixture), on the profile the harness built: legacy
or 2026 defaults, with or without proposal 009 (INTERNPILOT_AFTER_MIGRATIONS). Staging is the 2026 profile with 009.

- on every profile 007 leaves exactly the 29 reviewed grants on its own objects and moves no grant of 001-006
- after 009 and 007 the measured matrix is exactly the combined target, and only the reviewed exposure remains
- every Data API role can do exactly that target, tried statement by statement; no lock, no sequence, no direct write
- the read-only (EXPLAIN-only) probe the hosted commands use sees 007's column grants, for SELECT as well
- the whole-database comparison accepts exactly what 007 adds and nothing else
- after 007 the only rows anywhere are the reference rows of pipeline_transitions
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from internpilot import dbcheck, privileges, privprobe
from internpilot.privileges import grant_model

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import staging_validate as sv

ROLES = ("public", "anon", "authenticated", "service_role")
RISKY = {"INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN"}


def apply_007(db) -> None:
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_007)


def after_009(db) -> None:
    if grant_model(db) != "009":
        pytest.skip("proposal 009 is not applied on this profile (staging has it since G-C3)")


def test_007_leaves_exactly_the_reviewed_grants_on_its_own_objects_whatever_the_defaults(db):
    before = privileges.acl_snapshot(db)
    assert dbcheck.split_007_acl(before) == (before, [])
    apply_007(db)
    rest, seven = dbcheck.split_007_acl(privileges.acl_snapshot(db))
    assert seven == dbcheck.expected_007_grants() and len(seven) == 29
    assert sorted(map(tuple, rest)) == sorted(map(tuple, before))               # no grant on a 001-006 object moved
    assert not [f"{n}: {d}" for n, ok, d in dbcheck.verify_007_privileges(db) if not ok]


def test_after_009_and_007_the_matrix_is_exactly_the_combined_target(db):
    after_009(db)
    assert privileges.audit(privileges.matrix(db), privileges.TARGET_009) == []
    apply_007(db)
    m = privileges.matrix(db)
    assert privileges.audit(m, privileges.TARGET_007) == []
    assert privileges.exposures(m) == list(privileges.ACCEPTED_EXPOSURES_009)   # 007 adds no exposure
    assert privileges.audit(m, privileges.TARGET_009) != []                     # the 009 target alone no longer fits
    assert grant_model(db) == "009"


@pytest.mark.parametrize("role", ROLES)
def test_after_007_each_role_can_do_exactly_the_combined_target(db, role):
    after_009(db)
    apply_007(db)
    observed = privprobe.probe(db, role)
    assert privprobe.compare(observed, privprobe.target_007(role, db)) == []
    assert privprobe.compare(observed, privprobe.declared(db, role)) == []
    for rel, privs in observed["tables"].items():
        assert not RISKY & set(privs), f"{role} on {rel}: {privs}"
    assert observed["lock_access_exclusive"] == []                              # column grants never allow LOCK
    assert all(v == [] for v in observed["sequences"].values())                 # the identity sequence is for nobody
    assert observed["schema"] == ["USAGE"]
    on_pipeline = {(c[1], c[2]) for c in observed["columns"] if c[0] == "opportunity_pipeline"}
    if role == "service_role":
        assert on_pipeline == ({(c, "UPDATE") for c in dbcheck.EVALUATION_COLUMNS} | {("job_id", "SELECT"), ("owner_id", "SELECT")})
        assert observed["tables"]["opportunity_pipeline"] == []                 # no table-level right at all
    else:
        assert on_pipeline == set()
    assert observed["tables"]["opportunity_pipeline"] == (["SELECT"] if role == "authenticated" else [])


@pytest.mark.parametrize("role", ROLES[1:])
def test_the_read_only_probe_sees_the_column_grants_of_007(db, role):
    after_009(db)
    apply_007(db)
    observed = privprobe.probe(db, role, read_only=True)
    assert observed["mode"] == "read-only"
    assert privprobe.compare(observed, privprobe.read_only_view(privprobe.target_007(role, db))) == []
    assert privprobe.compare(observed, privprobe.read_only_view(privprobe.declared(db, role))) == []
    if role == "service_role":
        assert ["opportunity_pipeline", "owner_id", "SELECT"] in observed["columns"]
        assert sum(c[0] == "opportunity_pipeline" and c[2] == "UPDATE" for c in observed["columns"]) == 11


def test_the_read_only_probe_reports_a_grant_007_must_not_leave(db):
    after_009(db)
    apply_007(db)
    db.execute("grant select (state) on table public.opportunity_pipeline to service_role")
    observed = privprobe.probe(db, "service_role", read_only=True)
    diff = privprobe.compare(observed, privprobe.read_only_view(privprobe.target_007("service_role", db)))
    assert diff == ["service_role: column SELECT on opportunity_pipeline.state observed, not expected"]
    db.execute("grant update on table public.opportunity_pipeline to anon")
    diff = privprobe.compare(privprobe.probe(db, "anon", read_only=True), privprobe.read_only_view(privprobe.target_007("anon", db)))
    assert diff == ["anon: UPDATE on opportunity_pipeline observed, not expected"]
    assert privileges.audit(privileges.matrix(db), privileges.TARGET_007) != []


def test_the_whole_database_comparison_accepts_exactly_what_007_adds(db):
    before = sv.connect_snapshot(db)
    apply_007(db)
    changes = sv.snapshot_changes(before, sv.connect_snapshot(db))
    assert changes == sv.expected_changes_for_007(db, before)
    assert set(changes) == {"functions", "policies", "relations"}               # roles, defaults, extensions ... untouched
    assert len(changes["policies"]["added"]) == 6 and changes["policies"]["removed"] == []
    db.execute("create table public.not_in_007 (id int primary key)")           # anything else is a difference
    assert sv.snapshot_changes(before, sv.connect_snapshot(db)) != sv.expected_changes_for_007(db, before)


def test_the_inventory_minus_007_is_the_inventory_before_007(db):
    s0b = sv._as_lists(dbcheck.catalogue_snapshot(db))
    apply_007(db)
    s1 = sv._as_lists(dbcheck.catalogue_snapshot(db))
    assert dbcheck.snapshot_diff(s0b, dbcheck.without_007(s1)) == []
    assert dbcheck.snapshot_digest(dbcheck.without_007(s1)) == dbcheck.snapshot_digest(s0b)
    assert dbcheck.snapshot_diff(s0b, s1) != []


def test_after_007_the_only_rows_are_the_reference_rows(db):
    apply_007(db)
    # The harness database is shared: other tests commit audit events, which can never be deleted. Empty every table
    # that holds rows inside this transaction (rolled back by the fixture), so the check starts from staging's state.
    busy = [t for t, n in dbcheck.table_rows(db).items() if n and t != "pipeline_transitions"]
    if busy:
        db.execute("truncate " + ", ".join(f'public."{t}"' for t in busy) + " cascade")
    name, ok, detail = dbcheck.only_reference_rows(db)
    assert ok and detail == f"pipeline_transitions={dbcheck.transition_count()}" and str(dbcheck.transition_count()) in name
    assert dbcheck.transition_count() == sum(dbcheck.table_rows(db).values()) == 51
    owner = "abababab-5555-4555-8555-abababababab"
    db.execute("insert into auth.users(id, email) values (%s, 'gd@example.test') on conflict do nothing", (owner,))
    db.execute("insert into public.app_owner(owner_id) values (%s)", (owner,))
    name, ok, detail = dbcheck.only_reference_rows(db)
    assert not ok and "app_owner" in detail
    db.execute("delete from public.app_owner")
    db.execute("delete from public.pipeline_transitions where ctid = (select min(ctid) from public.pipeline_transitions)")
    assert dbcheck.only_reference_rows(db)[1] is False                          # a missing reference row is caught too
