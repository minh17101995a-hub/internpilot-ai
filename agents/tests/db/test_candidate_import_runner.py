"""Candidate Intelligence import runner (scripts/p2_hosted_validate.py --phase import-candidate / rollback-import) against
the local schema with migration 004 applied. A SYNTHETIC package of the same shape as the owner's (1 profile, 6 roles,
7 achievements, 27 skills, 3+3 projects, 2 education rows, 19 CV refs, 16 drafted + 30 researched opportunities) is generated
here; the real package never enters a test.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
PROPOSAL = REPO / "db" / "proposals" / "004_p3_candidate_history.proposed.sql"
O = uuid.UUID("cdcdcdcd-3333-4333-8333-cdcdcdcdcdcd")
WEB_ENV = {"OWNER_USER_ID": str(O)}


def synthetic_package(d: Path) -> None:
    (d / "data").mkdir(parents=True); (d / "config").mkdir(); (d / "metadata").mkdir()
    def w(name, headers, rows):
        with (d / name).open("w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=headers); wr.writeheader(); wr.writerows(rows)
    (d / "data/candidate_profile.json").write_text(json.dumps({
        "identity": {"full_name": "Synthetic Person", "email": "s@example.test", "phone": "+65 0000 0000", "linkedin": "https://www.linkedin.com/in/x", "citizenship_status": "UNKNOWN"},
        "positioning": {"career_narrative": "n", "status": "USER_REPORTED"},
        "education": [{"institution": "U1", "degree": "MSc", "start": "2026-08", "expected_graduation": "2027-08", "source": "CV", "graduation_status": "CV_REPORTED"},
                      {"institution": "U0", "degree": "BA", "start": "2013-08", "end": "2017-06", "source": "CV"}],
        "internship": {"student_pass_claimed": True, "school_internship_window_reported": {"start": "2027-01-04", "end": "2027-07-11"}, "preferred_duration_months": 6,
                       "credit_bearing_minimum_weeks": 10, "location_preference": "Singapore", "source": "Conversation"},
        "work_preferences": {"target_role_families": ["AI Product"], "industries_with_existing_experience": ["Fintech"], "industries_of_interest": ["Payments"], "less_preferred": [], "status": "USER_REPORTED"}}))
    w("data/employment_history.csv", ["employer", "role", "start_date", "end_date", "context", "responsibilities", "evidence_status", "source"],
      [{"employer": f"Emp{i}", "role": f"Role{i}", "start_date": f"20{19+i}-01", "end_date": "" if i == 5 else f"20{19+i}-12", "context": "c", "responsibilities": "r", "evidence_status": "VERIFIED", "source": "university Resume V3"} for i in range(6)])
    w("data/achievements.csv", ["organization", "metric", "value", "unit", "period_or_context", "verification_scope", "status", "source"],
      [{"organization": f"Emp{i%3}", "metric": f"Metric{i}", "value": f"{1000*(i+1)}+", "unit": "users", "period_or_context": "2024", "verification_scope": "Candidate CV claim", "status": "VERIFIED", "source": "university Resume V3"} for i in range(7)])
    w("data/skills_inventory.csv", ["skill", "context", "verification_status", "evidence", "proficiency_or_caveat", "source"],
      [{"skill": f"Skill{i}", "context": "PROFESSIONAL" if i < 12 else "ACADEMIC", "verification_status": "VERIFIED" if i < 12 else "USER_REPORTED", "evidence": "e", "proficiency_or_caveat": "", "source": "Conversation"} for i in range(27)])
    (d / "data/projects_registry.json").write_text(json.dumps(
        [{"name": f"Project{i}", "type": "PROFESSIONAL", "cv_eligible": True, "results": ["x"], "status": "VERIFIED_IN_CANDIDATE_CV"} for i in range(3)]
        + [{"name": n, "type": "SMALL_COURSE_GROUP_EXERCISE", "cv_eligible": False, "status": "USER_EXCLUDED_FROM_MAIN_CV"} for n in ("Exercise A", "Exercise B", "Exercise C")]))
    cv_h = ["cv_id", "filename_or_title", "target_role", "employer", "approx_creation_date", "status", "artifact_status", "submission_evidence", "source"]
    cvs = [{"cv_id": f"CV-00{i}", "filename_or_title": f"base{i}.pdf", "target_role": "", "employer": "", "approx_creation_date": "2026-09", "status": "BASE_REFERENCE" if i == 3 else "EARLY_DRAFT", "artifact_status": "FILE_REFERENCED_NOT_INCLUDED", "submission_evidence": "", "source": "c"} for i in (1, 2, 3)]
    cvs += [{"cv_id": f"CV-00{i}", "filename_or_title": f"t{i}.pdf", "target_role": "PM", "employer": f"Co{i}", "approx_creation_date": "2026-09", "status": "CV_DRAFTED", "artifact_status": "FILE_REFERENCED_NOT_INCLUDED", "submission_evidence": "", "source": "c"} for i in range(4, 10)]
    cvs += [{"cv_id": f"CV-{i}", "filename_or_title": f"draft{i}", "target_role": "R", "employer": f"Co{i}", "approx_creation_date": "2026-10", "status": "ASSISTANT_DRAFTED", "artifact_status": "TEXT_DRAFT_NOT_PDF", "submission_evidence": "", "source": "c"} for i in range(101, 111)]
    w("data/cv_version_registry.csv", cv_h, cvs)
    jobs_h = ["application_id", "company", "exact_or_research_role", "location", "job_url", "date_found", "source_snapshot_date", "source", "cv_version_id", "cv_artifact_status", "cover_letter_version", "application_status", "submitted_date", "submission_evidence", "interview_date", "offer_details", "job_status_live_verified", "eligibility_result", "next_action"]
    base = {k: "" for k in jobs_h}
    rows = []
    for i in range(1, 47):
        drafted = i <= 16
        rows.append({**base, "application_id": f"APP-{i:03d}", "company": f"Company{i%9}", "exact_or_research_role": f"Role {i}", "location": "Singapore",
                     "source": "Conversation" if drafted else "Deep Research snapshot", "source_snapshot_date": "" if drafted else "2026-10-24",
                     "cv_version_id": (f"CV-00{i+3}" if i <= 6 else f"CV-{i+94}") if drafted else "", "application_status": "CV_DRAFTED" if drafted else "RESEARCHED",
                     "job_status_live_verified": "NO", "eligibility_result": "NEEDS_CONFIRMATION"})
    w("data/application_master_tracker.csv", jobs_h, rows)
    w("data/employer_targets.csv", ["employer", "target_type", "application_status", "role_confirmed", "source"], [])
    (d / "config/matching_rules.json").write_text(json.dumps({"soft_fit_weights_proposed": {"a": 100}, "hard_eligibility_checks": [{"rule": "citizenship_or_residency", "status": "UNKNOWN"}]}))
    (d / "config/application_workflow.json").write_text("{}")
    (d / "metadata/source_manifest.json").write_text("{}")
    (d / "README.md").write_text("synthetic\n"); (d / "OPEN_QUESTIONS.md").write_text("-\n"); (d / "CLAUDE_CODE_HANDOFF.md").write_text("-\n")


@pytest.fixture()
def staged(tmp_path):
    pkg = tmp_path / "pkg"; synthetic_package(pkg)
    out = tmp_path / "staged"
    subprocess.run([sys.executable, "-I", str(REPO / "scripts" / "p3_candidate_import.py"), "--package", str(pkg), "--out", str(out)], check=True, capture_output=True)
    return out


@pytest.fixture()
def v():
    spec = importlib.util.spec_from_file_location("p2v_import", REPO / "scripts" / "p2_hosted_validate.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.RESULTS.clear(); m.LINES.clear()
    return m


@pytest.fixture(scope="module")
def dsn_004(pg_dsn):
    """A separate database cloned from the harness schema with migration 004 applied, so the validator can use real
    autocommit connections and real transactions (require_idle refuses to write inside an open transaction)."""
    if "host=" not in pg_dsn:
        pytest.skip("hosted mode: the import runner is exercised only on the local harness")
    admin = pg_dsn.replace("dbname=internpilot_test", "dbname=postgres")
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute("drop database if exists internpilot_import_test")
        c.execute("create database internpilot_import_test template internpilot_test")
    dsn = pg_dsn.replace("dbname=internpilot_test", "dbname=internpilot_import_test")
    spec = importlib.util.spec_from_file_location("p2v_import_setup", REPO / "scripts" / "p2_hosted_validate.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    with psycopg.connect(dsn, autocommit=True) as c:
        if c.execute("select to_regclass('public.prior_opportunities') is null").fetchone()[0]:
            c.execute(PROPOSAL.read_text())  # harness already applies supabase/migrations/..._004 since 22ac329
        c.execute("create schema if not exists supabase_migrations")
        c.execute("create table if not exists supabase_migrations.schema_migrations(version text primary key, name text, statements text[])")
        c.execute("insert into supabase_migrations.schema_migrations(version, name) values (%s,'001'),(%s,'002'),(%s,'003'),(%s,'004') on conflict do nothing",
                  (m.MIG["001"], m.MIG["002"], m.MIG["003"], m.MIG["004"]))
    yield dsn
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute("drop database if exists internpilot_import_test")


@pytest.fixture()
def db(dsn_004, v):
    """Autocommit connection with the owner and a few P2-style rows; all owner rows removed afterwards."""
    c = psycopg.connect(dsn_004, autocommit=True, row_factory=psycopg.rows.tuple_row)
    c.execute("insert into auth.users(id,email) values (%s,'o@example.test') on conflict do nothing", (O,))
    c.execute("delete from public.app_owner"); c.execute("insert into public.app_owner(owner_id) values (%s)", (O,))
    sid = c.execute("insert into public.job_sources(owner_id, provider, site_token) values (%s,'fixture','synthetic-board') returning id", (O,)).fetchone()[0]
    c.execute("insert into public.jobs(owner_id, source_id, external_job_id, canonical_key, employer, title, original_url) values (%s,%s,'x1','fixture:synthetic-board:x1','S','T','https://example.test/1')", (O, sid))
    yield c
    c.execute("alter table public.prior_opportunity_events disable trigger trg_prior_opportunity_events_immutable")
    c.execute("delete from public.prior_opportunity_events where owner_id=%s", (O,))
    c.execute("alter table public.prior_opportunity_events enable trigger trg_prior_opportunity_events_immutable")
    c.execute("alter table public.prior_opportunities disable trigger trg_prior_opportunities_guard")
    for t in ("prior_opportunities", "evidence_facts", "candidate_profiles", "import_batches", "jobs", "job_sources", "work_items", "agent_runs"):
        c.execute(f"delete from public.{t} where owner_id=%s", (O,))
    c.execute("alter table public.prior_opportunities enable trigger trg_prior_opportunities_guard")
    c.execute("alter table public.audit_events disable trigger trg_audit_immutable")
    c.execute("delete from public.audit_events where owner_id=%s", (O,))
    c.execute("alter table public.audit_events enable trigger trg_audit_immutable")
    c.execute("delete from public.app_owner where owner_id=%s", (O,))
    c.close()


def failed(v):
    return [n for n, ok, _ in v.RESULTS if not ok]


def test_dry_run_changes_nothing_and_plans_exact_counts(db, v, staged):
    v.phase_import_candidate(db, "", staged, False, WEB_ENV)
    assert failed(v) == [], failed(v)
    out = "\n".join(v.LINES)
    assert "DRY RUN complete: nothing changed" in out
    assert "evidence_facts(45" in out and "prior_opportunities(46: 16 cv_drafted + 30 researched" in out
    for t in ("import_batches", "evidence_facts", "prior_opportunities", "candidate_profiles"):
        assert db.execute(f"select count(*) from public.{t} where owner_id=%s", (O,)).fetchone()[0] == 0


def test_approved_import_exact_counts_then_duplicate_import_inserts_zero(db, v, staged):
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert failed(v) == [], failed(v)
    counts = {t: db.execute(f"select count(*) from public.{t} where owner_id=%s", (O,)).fetchone()[0] for t in ("import_batches", "candidate_profiles", "evidence_facts", "prior_opportunities", "prior_opportunity_events")}
    assert counts == {"import_batches": 1, "candidate_profiles": 1, "evidence_facts": 45, "prior_opportunities": 46, "prior_opportunity_events": 46}
    assert db.execute("select count(*) from public.evidence_facts where verified_by_owner").fetchone()[0] == 0
    assert db.execute("select count(*) from public.prior_opportunities where submission_state<>'unknown' or progress_state<>'none'").fetchone()[0] == 0
    assert db.execute("select count(*) from public.confirmed_prior_applications").fetchone()[0] == 0
    assert db.execute("select count(*) from public.application_packages").fetchone()[0] == 0
    assert db.execute("select count(*) from public.approvals").fetchone()[0] == 0
    assert db.execute("select count(*) from public.applications").fetchone()[0] == 0
    assert db.execute("select count(*) from public.audit_events where event_type='candidate_import'").fetchone()[0] == 2
    assert db.execute("select work_auth_status, school_eligibility_status from public.candidate_profiles").fetchone() == ("unknown", "unknown")
    # trust classes preserved from the plan — post-006 importer rule: only CV provenance is cv_reported (18); the 27
    # conversation-sourced skills are self_reported / class T2 even where the package marked them VERIFIED
    assert db.execute("select trust, count(*) from public.evidence_facts group by 1 order by 1").fetchall() == [("cv_reported", 18), ("self_reported", 27)]
    assert db.execute("select evidence_class, count(*) from public.evidence_facts group by 1 order by 1").fetchall() == [("T2", 27), ("T3", 18)]
    assert db.execute("select count(*) from public.evidence_facts where trust='cv_reported' and split_part(source_ref,':',1) not in ('T1','T3')").fetchone()[0] == 0
    # second run: idempotent
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert failed(v) == [], failed(v)
    out = "\n".join(v.LINES)
    assert "facts_inserted=0" in out and "opportunities_inserted=0" in out
    counts2 = {t: db.execute(f"select count(*) from public.{t} where owner_id=%s", (O,)).fetchone()[0] for t in counts}
    assert counts2 == counts


def test_failed_group_rolls_back_only_that_group(db, v, staged, monkeypatch):
    real = v._import_keep_fingerprint
    calls = {"n": 0}
    def tamper(conn, owner, batch, audit_max):
        calls["n"] += 1
        fp = real(conn, owner, batch, audit_max)
        if calls["n"] == 3:  # 1 = before, 2 = inside group B, 3 = inside group C
            fp["jobs"] = ("tampered",)
        return fp
    monkeypatch.setattr(v, "_import_keep_fingerprint", tamper)
    with pytest.raises(RuntimeError, match="group C"):
        v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert db.execute("select count(*) from public.evidence_facts").fetchone()[0] == 45          # group B committed
    assert db.execute("select count(*) from public.prior_opportunities").fetchone()[0] == 0       # group C rolled back
    assert db.execute("select count(*) from public.prior_opportunity_events").fetchone()[0] == 0


def test_cross_owner_import_is_rejected(db, v, staged):
    v.phase_import_candidate(db, "", staged, True, {"OWNER_USER_ID": str(uuid.uuid4())})
    assert "owner identity: hosted app_owner == OWNER_USER_ID (apps/web/.env.local)" in failed(v)
    assert "REFUSED" in "\n".join(v.LINES)
    assert db.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    assert db.execute("select count(*) from public.import_batches").fetchone()[0] == 0


def test_plan_tampering_is_rejected(db, v, staged):
    plan_path = staged / "staged_import_plan.json"
    plan = json.loads(plan_path.read_text())
    plan["evidence_facts"][0]["verified_by_owner"] = True
    plan_path.write_text(json.dumps(plan))
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert "plan: every fact is unverified" in failed(v)
    assert db.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    plan["evidence_facts"][0]["verified_by_owner"] = False
    plan["prior_applications"][0]["submission_status"] = "submitted"
    plan_path.write_text(json.dumps(plan))
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert "plan: no opportunity is submitted" in failed(v)


def test_keep_set_preserves_p2_rows_and_rollback_is_dry_run_first(db, v, staged):
    before = db.execute("select md5(string_agg(j::text, '|' order by j.id)) from public.jobs j").fetchone()[0]
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    assert failed(v) == []
    assert db.execute("select md5(string_agg(j::text, '|' order by j.id)) from public.jobs j").fetchone()[0] == before
    batch = str(db.execute("select id from public.import_batches").fetchone()[0])
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_rollback_import(db, batch[:8], False)
    assert failed(v) == [] and "DRY RUN complete" in "\n".join(v.LINES)
    assert db.execute("select count(*) from public.prior_opportunities").fetchone()[0] == 46
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_rollback_import(db, batch[:8], True)
    assert failed(v) == [], failed(v)
    assert db.execute("select count(*) from public.prior_opportunities").fetchone()[0] == 0
    assert db.execute("select count(*) from public.evidence_facts").fetchone()[0] == 0
    assert db.execute("select count(*) from public.candidate_profiles").fetchone()[0] == 1  # profile version kept
    assert db.execute("select status from public.import_batches").fetchone()[0] == "rolled_back"
    # a verified fact blocks a later rollback attempt (second import of a new batch)
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_rollback_import(db, "00000000", True)
    assert "batch prefix matches exactly one import batch" in failed(v)
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_rollback_import(db, "%", True)  # wildcards are refused outright
    assert "batch id prefix is 8-36 hex/dash characters" in failed(v)


def test_retry_after_group_c_failure_completes_without_duplicating_group_b(db, v, staged, monkeypatch):
    """Owner's item 7: B commits, C fails → a plain re-run finishes C, inserts nothing new for B, and ends consistent."""
    real = v._import_keep_fingerprint
    calls = {"n": 0}
    def tamper(conn, owner, batch, audit_max):
        calls["n"] += 1
        fp = real(conn, owner, batch, audit_max)
        if calls["n"] == 3:
            fp["jobs"] = ("tampered",)
        return fp
    monkeypatch.setattr(v, "_import_keep_fingerprint", tamper)
    with pytest.raises(RuntimeError, match="group C"):
        v.phase_import_candidate(db, "", staged, True, WEB_ENV)
    monkeypatch.setattr(v, "_import_keep_fingerprint", real)
    v.RESULTS.clear(); v.LINES.clear()
    v.phase_import_candidate(db, "", staged, True, WEB_ENV)  # retry, same command
    assert failed(v) == [], failed(v)
    out = "\n".join(v.LINES)
    assert "profile_inserted=0 facts_inserted=0" in out and "opportunities_inserted=46" in out
    counts = {t: db.execute(f"select count(*) from public.{t} where owner_id=%s", (O,)).fetchone()[0] for t in ("import_batches", "candidate_profiles", "evidence_facts", "prior_opportunities", "prior_opportunity_events")}
    assert counts == {"import_batches": 1, "candidate_profiles": 1, "evidence_facts": 45, "prior_opportunities": 46, "prior_opportunity_events": 46}
    groups = [r[0] for r in db.execute("select metadata->>'group' from public.audit_events where event_type='candidate_import' order by id").fetchall()]
    assert groups == ["B", "B", "C"]  # the failed C attempt left no audit row (its transaction rolled back)
