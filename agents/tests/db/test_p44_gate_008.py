"""P4.4 008 gate: what the staging validator will check after proposal 008 (upload verification), exercised on the local
throwaway database first. 007 and 008 are applied inside the test's own transaction (rolled back by the fixture), on the
profile the harness built. Staging is the 2026 profile with 009, and since G-D with 007.

- on every profile 008 adds exactly the recorded inventory rows and one grant, sets the bucket limits, and its rollback
  restores the inventory
- after 009, 007 and 008 the measured matrix is exactly the combined target; every role can do exactly that
- the whole-database comparison and the comparison outside public accept exactly what 008 adds: one function, one policy
- the capability checks pass here and catch a condition no snapshot shows (row-level security off on storage.objects)

The behaviour of the function and of the delete policy is in test_p44_migration_007.py (test_008_...).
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


def apply_007_and_008(db) -> None:
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_007)
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_008)


def after_009(db) -> None:
    if grant_model(db) != "009":
        pytest.skip("proposal 009 is not applied on this profile (staging has it since G-C3)")


def test_008_adds_exactly_the_recorded_rows_and_its_rollback_restores_the_inventory(db):
    s0, acl0 = sv._as_lists(dbcheck.catalogue_snapshot(db)), privileges.acl_snapshot(db)
    assert dbcheck.no_008_objects(db)[1] and dbcheck.split_008(s0) == (s0, {})
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_008)
    rest, own = dbcheck.split_008(sv._as_lists(dbcheck.catalogue_snapshot(db)))
    assert rest == s0 and own == dbcheck.expected_008()                          # the file scripts/g008_rehearsal.py records
    others, eight = dbcheck.split_008_acl(privileges.acl_snapshot(db))
    assert eight == dbcheck.expected_008_grants() and sorted(map(tuple, others)) == sorted(map(tuple, acl0))
    assert dbcheck.buckets(db) == dbcheck.BUCKETS_AFTER_008
    assert not dbcheck.no_008_objects(db)[1]
    assert [n for n, ok, _ in dbcheck.verify_008(db) if not ok] == []
    dbcheck.apply_sql(db, dbcheck.ROLLBACK_008)
    assert dbcheck.no_008_objects(db)[1] and sv._as_lists(dbcheck.catalogue_snapshot(db)) == s0
    assert dbcheck.buckets(db) == dbcheck.BUCKETS_BEFORE_008


def test_after_009_007_and_008_the_matrix_is_exactly_the_combined_target(db):
    after_009(db)
    apply_007_and_008(db)
    m = privileges.matrix(db)
    assert privileges.audit(m, privileges.TARGET_008) == []
    assert privileges.exposures(m) == list(privileges.ACCEPTED_EXPOSURES_009)    # 008 adds no exposure
    assert privileges.audit(m, privileges.TARGET_007) == [f"function {dbcheck.FUNCTION_008} (SECURITY DEFINER): authenticated can execute"]


@pytest.mark.parametrize("role", ROLES)
def test_after_008_each_role_can_do_exactly_the_combined_target(db, role):
    after_009(db)
    apply_007_and_008(db)
    observed = privprobe.probe(db, role)
    assert privprobe.compare(observed, privprobe.target_008(role, db)) == []
    assert privprobe.compare(observed, privprobe.declared(db, role)) == []
    assert (dbcheck.FUNCTION_008 in observed["functions"]) is (role == "authenticated")
    assert observed["lock_access_exclusive"] == [] and all(v == [] for v in observed["sequences"].values())


def test_the_whole_database_comparison_accepts_exactly_what_008_adds(db):
    before = sv.connect_snapshot(db)
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_008)
    changes = sv.snapshot_changes(before, sv.connect_snapshot(db))
    assert changes == sv.expected_changes_for_008(before) and set(changes) == {"functions", "policies"}
    assert changes["policies"] == {"added": [list(dbcheck.POLICY_008)], "removed": []}
    db.execute("create policy another_delete on storage.objects for delete to authenticated using (false)")
    assert sv.snapshot_changes(before, sv.connect_snapshot(db)) != sv.expected_changes_for_008(before)
    failed = [n for n, ok, _ in dbcheck.verify_008(db) if not ok]
    assert failed == ["it is the only policy that lets anyone delete from storage.objects"]


def test_outside_public_the_only_difference_is_the_reviewed_policy(db):
    outside = sv._as_lists(privprobe.outside_snapshot(db))
    dbcheck.apply_sql(db, dbcheck.PROPOSAL_008)
    now = sv._as_lists(privprobe.outside_snapshot(db))
    assert len(privprobe.snapshot_differences(outside, now)) == 1                # 008 is allowed exactly this one
    want = {**outside, "policies_outside": [*outside["policies_outside"], *dbcheck.expected_008()["policies"]]}
    assert privprobe.snapshot_differences(want, now) == []
    db.execute("create policy another on storage.buckets for select to anon using (true)")   # anything else outside public is a difference
    assert privprobe.snapshot_differences(want, sv._as_lists(privprobe.outside_snapshot(db))) != []


def test_the_capability_checks_pass_here_and_catch_what_no_snapshot_shows(db):
    checks = {n: ok for n, ok, _ in sv.g008_capability_checks(db)}
    reads = next(n for n in checks if "candidate_documents" in n)
    rls = next(n for n in checks if n.startswith("row-level security is on for storage.objects"))
    assert checks[reads] is (grant_model(db) != "2026")                          # the 2026 defaults lack that SELECT until 009
    assert all(ok for n, ok in checks.items() if n != reads)
    before = dbcheck.snapshot_digest(sv.connect_snapshot(db))
    db.execute("alter table storage.objects disable row level security")
    assert {n: ok for n, ok, _ in sv.g008_capability_checks(db)}[rls] is False
    assert dbcheck.snapshot_digest(sv.connect_snapshot(db)) == before            # the whole-database snapshot does not see it
