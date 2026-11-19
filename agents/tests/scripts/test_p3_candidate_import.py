"""Dry-run import invariants, run against a package regenerated from the owner's generator script when present,
otherwise against a tiny synthetic package. No database, no network."""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "p3_candidate_import.py"


def _mini_package(d: Path) -> None:
    (d / "data").mkdir(parents=True); (d / "config").mkdir(); (d / "metadata").mkdir()
    (d / "data/candidate_profile.json").write_text(json.dumps({
        "identity": {"full_name": "X", "email": "x@example.test", "phone": "+65 0000 0000", "citizenship_status": "UNKNOWN"},
        "positioning": {"career_narrative": "n", "status": "USER_REPORTED"},
        "education": [{"institution": "U", "degree": "MSc", "start": "2026-08", "expected_graduation": "2027-08", "source": "CV", "graduation_status": "CV_REPORTED"}],
        "internship": {"student_pass_claimed": True, "school_internship_window_reported": None, "preferred_duration_months": 6, "credit_bearing_minimum_weeks": 10, "location_preference": "Singapore", "source": "Conversation"},
        "work_preferences": {"target_role_families": ["AI Product"], "industries_with_existing_experience": [], "industries_of_interest": [], "less_preferred": [], "status": "USER_REPORTED"}}))
    def w(name, headers, rows):
        with (d / name).open("w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=headers); wr.writeheader(); wr.writerows(rows)
    w("data/employment_history.csv", ["employer", "role", "start_date", "end_date", "context", "responsibilities", "evidence_status", "source"],
      [{"employer": "Acme", "role": "Lead", "start_date": "2023-01", "end_date": "", "context": "", "responsibilities": "r", "evidence_status": "VERIFIED", "source": "university Resume V3"},
       {"employer": "acme", "role": "Analyst", "start_date": "2021-01", "end_date": "2022-12", "context": "", "responsibilities": "r", "evidence_status": "VERIFIED", "source": "university Resume V3"}])
    w("data/achievements.csv", ["organization", "metric", "value", "unit", "period_or_context", "verification_scope", "status", "source"],
      [{"organization": "Acme", "metric": "Users", "value": "1000+", "unit": "users", "period_or_context": "2024", "verification_scope": "Candidate CV claim", "status": "VERIFIED", "source": "university Resume V3"}])
    w("data/skills_inventory.csv", ["skill", "context", "verification_status", "evidence", "proficiency_or_caveat", "source"],
      [{"skill": "SQL", "context": "LEARNING", "verification_status": "USER_REPORTED", "evidence": "Tailored CVs", "proficiency_or_caveat": "Fundamentals", "source": "Conversation"}])
    (d / "data/projects_registry.json").write_text(json.dumps([{"name": "Exercise A", "type": "SMALL_COURSE_GROUP_EXERCISE", "cv_eligible": False, "status": "USER_EXCLUDED_FROM_MAIN_CV"},
                                                              {"name": "Growth", "type": "PROFESSIONAL", "cv_eligible": True, "results": ["x"], "status": "VERIFIED_IN_CANDIDATE_CV"}]))
    w("data/cv_version_registry.csv", ["cv_id", "filename_or_title", "target_role", "employer", "approx_creation_date", "status", "artifact_status", "submission_evidence", "source"],
      [{"cv_id": "CV-003", "filename_or_title": "base.pdf", "target_role": "", "employer": "", "approx_creation_date": "2026-09", "status": "BASE_REFERENCE", "artifact_status": "FILE_REFERENCED_NOT_INCLUDED", "submission_evidence": "", "source": "c"},
       {"cv_id": "CV-101", "filename_or_title": "draft", "target_role": "PM", "employer": "Beta", "approx_creation_date": "2026-10", "status": "ASSISTANT_DRAFTED", "artifact_status": "TEXT_DRAFT_NOT_PDF", "submission_evidence": "", "source": "c"}])
    jobs_h = ["application_id", "company", "exact_or_research_role", "location", "job_url", "date_found", "source_snapshot_date", "source", "cv_version_id", "cv_artifact_status", "cover_letter_version", "application_status", "submitted_date", "submission_evidence", "interview_date", "offer_details", "job_status_live_verified", "eligibility_result", "next_action"]
    base = {k: "" for k in jobs_h}
    w("data/application_master_tracker.csv", jobs_h, [
        {**base, "application_id": "APP-001", "company": "Beta", "exact_or_research_role": "Product Manager Intern, Payments", "location": "Singapore", "source": "Conversation", "cv_version_id": "CV-101", "application_status": "CV_DRAFTED"},
        {**base, "application_id": "APP-002", "company": "Beta", "exact_or_research_role": "Product Manager Intern", "location": "Singapore", "source": "Deep Research snapshot", "source_snapshot_date": "2026-10-24", "application_status": "RESEARCHED"},
        {**base, "application_id": "APP-003", "company": "Gamma", "exact_or_research_role": "Intern", "location": "Singapore", "source": "Conversation", "application_status": "SUBMITTED"}])
    w("data/employer_targets.csv", ["employer", "target_type", "application_status", "role_confirmed", "source"], [])
    (d / "config/matching_rules.json").write_text(json.dumps({"soft_fit_weights_proposed": {"career_alignment": 30, "transferable_skills": 25, "ai_technical_readiness": 15, "industry_experience": 15, "learning_value": 10, "employer_and_location_preference": 5},
                                                              "hard_eligibility_checks": [{"rule": "citizenship_or_residency", "status": "UNKNOWN"}]}))
    (d / "config/application_workflow.json").write_text("{}"); (d / "metadata/source_manifest.json").write_text("{}")


def run(pkg: Path, out: Path) -> dict:
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--package", str(pkg), "--out", str(out)], capture_output=True, text=True, check=True)
    return json.loads((out / "staged_import_plan.json").read_text()) | {"_stdout": r.stdout}


def test_dry_run_invariants_on_mini_package(tmp_path):
    pkg = tmp_path / "pkg"; _mini_package(pkg)
    plan = run(pkg, tmp_path / "out")
    assert all(not f["verified_by_owner"] for f in plan["evidence_facts"])            # VERIFIED never promoted
    assert {f["trust"] for f in plan["evidence_facts"] if f["category"] == "achievement"} == {"cv_reported"}
    assert [a["application_id"] for a in plan["prior_applications"]] == ["APP-001"]    # CV_DRAFTED stays unresolved
    assert plan["prior_applications"][0]["submission_status"] == "unresolved"
    assert [a["application_id"] for a in plan["research_leads"]] == ["APP-002"]       # research is not an application
    assert any(r["kind"] == "application" and r["id"] == "APP-003" for r in plan["rejected"])  # SUBMITTED without evidence rejected
    assert any(r["name"] == "Exercise A" for r in plan["rejected"])                    # excluded exercise never a fact
    assert plan["targeting_config"][0]["adopted"] is False                              # package weights not adopted
    assert plan["candidate_profiles"][0]["work_auth_status"] == "unknown"
    assert plan["near_duplicates"] and plan["near_duplicates"][0]["action"].startswith("owner review")
    s = json.dumps(plan)
    assert "x@example.test" not in s and "+65 0000" not in s                            # contact data never staged
    assert any("spelled" in i for i in plan["_stdout"].splitlines() if "Acme" in i or "acme" in i)


def test_script_has_no_database_or_network_imports():
    src = SCRIPT.read_text()
    for banned in ("psycopg", "supabase", "requests", "httpx", "urllib", "socket"):
        assert banned not in src, banned


def _load_import_module():
    spec = importlib.util.spec_from_file_location("p3_candidate_import", SCRIPT)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_verified_marker_never_raises_a_conversation_fact_to_cv_reported(tmp_path):
    """Migration 006 follow-up: the package's VERIFIED marker is not documentary. A conversation-sourced skill stays
    self_reported (T2-candidate provenance) even when marked VERIFIED; a CV-sourced skill is cv_reported."""
    pkg = tmp_path / "pkg"; _mini_package(pkg)
    with (pkg / "data/skills_inventory.csv").open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["skill", "context", "verification_status", "evidence", "proficiency_or_caveat", "source"])
        w.writerow({"skill": "Growth Strategy", "context": "PROFESSIONAL", "verification_status": "VERIFIED", "evidence": "Roles at Acme", "proficiency_or_caveat": "", "source": "Conversation and user confirmations"})
        w.writerow({"skill": "SQL Modelling", "context": "PROFESSIONAL", "verification_status": "VERIFIED", "evidence": "Dashboards", "proficiency_or_caveat": "", "source": "university Resume V3"})
    plan = run(pkg, tmp_path / "out")
    skills = {f["claim"].split(" [")[0]: f for f in plan["evidence_facts"] if f["category"] == "skill"}
    gs, sq, learning = skills["Growth Strategy"], skills["SQL Modelling"], skills["SQL"]
    assert gs["source_ref"].startswith("T2-candidate:") and (gs.get("trust_override") or gs["trust"]) == "self_reported"
    assert learning["source_ref"].startswith("T2-candidate:") and (learning.get("trust_override") or learning["trust"]) == "self_reported"
    assert sq["source_ref"].startswith("T3:") and (sq.get("trust_override") or sq["trust"]) == "cv_reported"
    assert not any(f["verified_by_owner"] for f in plan["evidence_facts"])
    assert "VERIFIED marker raised trust: 0" in plan["_stdout"]
    # no staged fact may carry cv_reported without CV provenance (the 006 origin rule)
    assert not [f for f in plan["evidence_facts"] if (f.get("trust_override") or f["trust"]) == "cv_reported" and not f["source_ref"].startswith(("T1:", "T3:"))]


def test_classify_source_agrees_with_the_006_origin_rule():
    m = _load_import_module()
    assert m.classify_source("Conversation and user confirmations through 2026-10-26", "VERIFIED") == ("T2-candidate", "self_reported")
    assert m.classify_source("Conversation", "USER_REPORTED") == ("T2-candidate", "self_reported")
    assert m.classify_source("university Resume V3; candidate CV history", "VERIFIED") == ("T3", "cv_reported")
    assert m.classify_source("Research snapshot 2026-10-24", "VERIFIED") == ("T4", "unverified_research")
    assert "owner_reported" not in {m.classify_source(s, "VERIFIED")[1] for s in ("Conversation", "cv", "Research")}
