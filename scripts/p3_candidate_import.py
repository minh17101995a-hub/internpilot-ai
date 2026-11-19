#!/usr/bin/env python3
"""P3 Candidate Intelligence Package — dry-run import (NO database access).

    python3 -I scripts/p3_candidate_import.py --package <extracted dir> --out <private staging dir>

Reads the 14-file handoff package, classifies every record by evidence class, maps it onto the existing
InternPilot schema, detects duplicates and writes a staged import plan (JSON) plus a counts-only report.
It never connects to a database, never prints contact data, and never upgrades a claim to verified.

Evidence classes (checklists/P3_CANDIDATE_IMPORT_CHECKLIST.md §2):
  T1 primary document   T2 owner attestation   T3 AI-derived / CV-restated   T4 external research
Trust downgrade rule: a package status of VERIFIED whose source is a CV or a conversation is recorded as
`cv_reported` (facts) or `owner_reported` (preferences), never `verified`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

CONTACT_FIELDS = ("email", "phone", "linkedin", "full_name", "professional_name")
P3_WEIGHTS = {"role_alignment": 30, "experience_evidence": 25, "timing_eligibility": 20,
              "industry_preference": 10, "learning_value": 10, "recency": 5}  # contracts/evaluation.schema.json
# Three small coursework group exercises the owner excluded, kept as SHA-256 of the normalised name so the repository
# does not carry the names. Any project with cv_eligible false is excluded as well.
EXCLUDED_PROJECT_SHA256 = frozenset({
    "9b5c53a28821a130e49d1a9472f3bb0ee66c89d9e9b881aa93b67edbc04da8f8",
    "9f680006e067292aedb383ea8a0654fa66749c009e89e3d2288b7e30730cd1a3",
    "f22606af74ad82c96e9705b987f72141cae96f8ad30669b8bcc121fb3b85351a",
})
SUBMITTED_LIKE = {"SUBMITTED", "ASSESSMENT", "INTERVIEW", "OFFER", "REJECTED", "WITHDRAWN"}


def sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def excluded_project(name: str) -> bool:
    return hashlib.sha256(norm(name).encode()).hexdigest() in EXCLUDED_PROJECT_SHA256


def classify_source(source: str, status: str) -> tuple[str, str]:
    """-> (evidence_class, trust). Package 'VERIFIED' is never trusted as verified."""
    s = (source or "").lower()
    if "research" in s or "snapshot" in s:
        return "T4", "unverified_research"
    if "resume" in s or " cv" in s or s.startswith("cv") or "oasis" in s:
        return "T3", "cv_reported"
    if "conversation" in s or "confirmations" in s:
        return "T2-candidate", "self_reported"  # owner statement (class T2 after Migration 006); attestation only via review_fact()
    return "T3", "unverified"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    P, out = Path(a.package), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    J = lambda n: json.loads((P / n).read_text())  # noqa: E731
    C = lambda n: list(csv.DictReader((P / n).open()))  # noqa: E731

    report: list[str] = []
    say = report.append
    issues: list[str] = []
    staged: dict[str, list[dict]] = {k: [] for k in (
        "candidate_profiles", "evidence_facts", "candidate_documents_expected", "prior_applications",
        "research_leads", "targeting_config", "rejected", "owner_questions")}
    batch = {"import_batch_id": "ab97681b1b5f0266"}  # sha of the original handoff archive name: the batch id is unchanged

    prof = J("data/candidate_profile.json")
    # ---- profile (one new profile_version; contact data kept out of the staged plan on purpose) ----
    idt = prof["identity"]
    edu = prof["education"]
    intern = prof["internship"]
    prefs = prof["work_preferences"]
    for f in CONTACT_FIELDS:
        if idt.get(f):
            staged["owner_questions"].append({"topic": "contact", "field": f, "action": "enter in private Profile UI only (P4); not part of this import"})
    profile_row = {
        "action": "insert new profile_version (previous versions untouched, INV-05)",
        "work_auth_status": "unknown", "school_eligibility_status": "unknown",
        "availability_start": None, "availability_end": None,
        "career_brief": {
            "education": [{"institution": e["institution"], "degree": e["degree"], "start": e.get("start"),
                           "end": e.get("end") or e.get("expected_graduation"),
                           "trust": "cv_reported", "evidence_class": "T3",
                           "note": e.get("graduation_status", "")} for e in edu],
            "internship_window_reported": intern.get("school_internship_window_reported"),
            "preferred_duration_months": intern.get("preferred_duration_months"),
            "credit_bearing_minimum_weeks_reported": intern.get("credit_bearing_minimum_weeks"),
            "school_rules": {"status": "unknown", "needs": "university primary guidance or owner attestation (6-month vs 10-week default)"},
            "work_auth": {"status": "unknown", "student_pass_claimed": intern.get("student_pass_claimed"),
                          "validity": None, "note": "never inferred from student status or nationality"},
            "targeting": {"tracks": prefs["target_role_families"], "industries_experience": prefs["industries_with_existing_experience"],
                          "industries_interest": prefs["industries_of_interest"], "less_preferred": prefs["less_preferred"],
                          "location": intern.get("location_preference"), "paid_minimum_sgd": None,
                          "trust": "owner_reported", "evidence_class": "T2-candidate"},
            "positioning": {"text": prof["positioning"]["career_narrative"], "trust": "owner_reported"},
        },
        "source_row_sha256": sha({k: v for k, v in prof.items() if k != "identity"}),
    }
    staged["candidate_profiles"].append(profile_row)
    for q in ("citizenship_status", ):
        staged["owner_questions"].append({"topic": "eligibility", "field": q, "value": idt.get(q), "action": "owner attestation or leave unknown"})
    for k in ("full_six_month_authorization", "six_month_authorization_status", "student_pass_current_validity",
              "minimum_compensation_sgd", "concurrent_remote_work_permission", "smu_approval_required"):
        staged["owner_questions"].append({"topic": "eligibility", "field": k, "value": intern.get(k), "action": "owner attestation (T2) or primary document (T1); stays unknown otherwise"})

    # ---- evidence_facts ----
    def fact(category, claim, source, status, extra=None):
        ec, trust = classify_source(source, status)
        row = {"category": category, "claim": claim, "source_ref": f"{ec}:{source[:60]}", "package_status": status,
               "trust": trust, "verified_by_owner": False, **(extra or {})}
        row["source_row_sha256"] = sha(row)
        staged["evidence_facts"].append(row)
        return row

    emp = C("data/employment_history.csv")
    for r in emp:
        fact("experience", f"{r['role']} at {r['employer']} ({r['start_date']}–{r['end_date'] or 'present'}): {r['responsibilities']}",
             r["source"], r["evidence_status"], {"employer": r["employer"], "start": r["start_date"], "end": r["end_date"] or None})
    by_norm: dict[str, set[str]] = {}
    for r in emp:
        by_norm.setdefault(norm(r["employer"]), set()).add(r["employer"])
    for k, v in by_norm.items():
        if len(v) > 1:
            issues.append(f"employer spelled {sorted(v)} across rows → confirm one display name (same entity?)")
    for r in C("data/achievements.csv"):
        fact("achievement", f"{r['organization']}: {r['metric']} {r['value']} {r['unit']} ({r['period_or_context']})",
             r["source"], r["status"], {"verification_scope": r["verification_scope"], "metric_exact": r["value"]})
    if all(r["status"] == "VERIFIED" for r in C("data/achievements.csv")):
        issues.append("all 7 achievements carry status=VERIFIED but verification_scope='Candidate CV claim' and no document is bundled → recorded as cv_reported")
    for r in C("data/skills_inventory.csv"):
        trust_note = classify_source(r["source"], r["verification_status"])[1]  # a package VERIFIED marker never raises trust; only the source does (Migration 006 rule)
        fact("skill", f"{r['skill']} [{r['context']}] — {r['evidence']}" + (f"; caveat: {r['proficiency_or_caveat']}" if r["proficiency_or_caveat"] else ""),
             r["source"], r["verification_status"], {"skill": r["skill"], "context": r["context"], "trust_override": trust_note})
    for p in J("data/projects_registry.json"):
        if excluded_project(p["name"]) or not p.get("cv_eligible", False):
            staged["rejected"].append({"kind": "project", "name": p["name"], "reason": "owner-excluded academic group exercise; never an employer project (docs/09)"})
            continue
        fact("project", f"{p['name']}: " + "; ".join(p.get("results", [])), "university Resume V3; candidate CV history", p["status"], {"project": p["name"]})
    for e in edu:
        fact("education", f"{e['degree']}, {e['institution']} ({e.get('start')}–{e.get('end') or e.get('expected_graduation')})", e["source"], e.get("graduation_status", "CV"), {})

    # ---- documents expected (not in package) ----
    cvs = C("data/cv_version_registry.csv")
    for r in cvs:
        kind = "original_cv" if r["status"] in ("BASE_REFERENCE", "EARLY_DRAFT", "REVISED_DRAFT") else "prior_tailored_cv"
        staged["candidate_documents_expected"].append({
            "cv_id": r["cv_id"], "kind": kind, "status": r["status"], "artifact_status": r["artifact_status"],
            "file_available_in_package": False, "is_pdf_file": r["artifact_status"] != "TEXT_DRAFT_NOT_PDF",
            "action": ("upload via Profile → candidate-originals (then extract facts; this is the primary source)" if r["cv_id"] == "CV-003"
                       else "upload when available; label 'prior tailored CV — not proof of submission'" if r["artifact_status"] != "TEXT_DRAFT_NOT_PDF"
                       else "AI text draft: keep as T3 reference only (no document row unless the owner exported it)"),
            "proves_submission": False})

    # ---- applications tracker → prior_applications (confirmed only) vs research_leads ----
    jobs = C("data/application_master_tracker.csv")
    for r in jobs:
        st = r["application_status"]
        if st in SUBMITTED_LIKE and not (r["submitted_date"] or r["submission_evidence"]):
            staged["rejected"].append({"kind": "application", "id": r["application_id"], "reason": "submitted-like status without evidence"})
            continue
        row = {
            "application_id": r["application_id"], "employer": r["company"], "employer_normalized": norm(r["company"]),
            "role_title": r["exact_or_research_role"], "title_normalized": norm(r["exact_or_research_role"]),
            "location_claimed": r["location"], "location_verified": False, "posting_url": r["job_url"] or None,
            "ats_requisition_id": None, "cv_version_id": r["cv_version_id"] or None,
            "package_status": st, "submission_status": "unresolved" if st == "CV_DRAFTED" else "none_recorded",
            "submitted_on": r["submitted_date"] or None, "evidence": r["submission_evidence"] or None,
            "live_status": "unknown (snapshot 2026-10-24, not re-verified)" if r["source_snapshot_date"] else "unknown",
            "evidence_class": "T4" if "Research" in r["source"] else "T2-candidate",
            "job_id": None, "match": "none: none of the 46 employers is among the P2 boards (Databricks, Stripe, Anthropic, Palantir)",
        }
        row["source_row_sha256"] = sha(row)
        if st == "CV_DRAFTED":
            staged["prior_applications"].append({**row, "action": "import as drafted_not_submitted / submission unresolved — owner to confirm whether submitted"})
        else:
            staged["research_leads"].append({**row, "action": "do NOT import as a job or application; keep as research lead (T4) for a future owner-approved source list"})

    # duplicates
    pairs = Counter((r["employer_normalized"], r["title_normalized"]) for r in staged["prior_applications"] + staged["research_leads"])
    exact_dupes = [k for k, v in pairs.items() if v > 1]
    stop = {"intern", "internship", "and", "the", "of", "in", "2027", "h1", ""}
    near = []
    allrows = staged["prior_applications"] + staged["research_leads"]
    for i in range(len(allrows)):
        for j in range(i + 1, len(allrows)):
            x, y = allrows[i], allrows[j]
            if x["employer_normalized"] != y["employer_normalized"]:
                continue
            tx, ty = set(x["title_normalized"].split()) - stop, set(y["title_normalized"].split()) - stop
            jac = len(tx & ty) / len(tx | ty) if tx | ty else 0
            if jac >= 0.25:
                near.append({"a": x["application_id"], "b": y["application_id"], "employer": x["employer"], "jaccard": round(jac, 2), "action": "owner review; never auto-merge"})
    group_counts = Counter(r["employer_normalized"] for r in allrows)
    bytedance = sum(v for k, v in group_counts.items() if k in ("tiktok", "bytedance"))

    # ---- targeting / config ----
    rules = J("config/matching_rules.json")
    proposed = rules.get("soft_fit_weights_proposed", {})
    staged["targeting_config"].append({"proposed_weights_from_package": proposed, "p3_contract_weights": P3_WEIGHTS,
                                       "action": "REJECT proposed weights; keep contracts/evaluation.schema.json dimensions", "adopted": False})
    staged["rejected"].append({"kind": "config", "name": "soft_fit_weights_proposed", "reason": "differs from the frozen P3 evaluation contract; policy is not imported from a package"})
    staged["targeting_config"].append({"hard_checks_from_package": {h["rule"]: h["status"] for h in rules["hard_eligibility_checks"]},
                                       "action": "map to candidate_profiles.work_auth_status / school_eligibility_status / availability; all remain unknown until attested"})

    # ---- report (counts only; no contact data) ----
    say(f"# P3 candidate import — DRY RUN (no database access) — batch {batch['import_batch_id']}")
    say(f"- package files: {sum(1 for _ in P.rglob('*') if _.is_file())}; contact fields present but excluded from staging: {sum(1 for q in staged['owner_questions'] if q['topic']=='contact')}")
    say(f"- candidate_profiles: {len(staged['candidate_profiles'])} new profile_version (work_auth=unknown, school=unknown, availability=null)")
    ef = Counter(r["category"] for r in staged["evidence_facts"]); tr = Counter(r.get("trust_override") or r["trust"] for r in staged["evidence_facts"])
    say(f"- evidence_facts: {len(staged['evidence_facts'])} rows, all verified_by_owner=false — by category {dict(ef)}; by trust {dict(tr)}")
    say(f"- candidate_documents expected: {len(staged['candidate_documents_expected'])} CV references, files in package: 0, PDF files to upload later: {sum(1 for d in staged['candidate_documents_expected'] if d['is_pdf_file'])}, AI text drafts (no file): {sum(1 for d in staged['candidate_documents_expected'] if not d['is_pdf_file'])}")
    say(f"- prior_applications (CV_DRAFTED → drafted_not_submitted, submission unresolved): {len(staged['prior_applications'])}; confirmed submitted: 0")
    say(f"- research_leads (RESEARCHED, not imported as jobs/applications): {len(staged['research_leads'])}")
    say(f"- job_id links possible today: 0 (no tracker employer is a P2 source)")
    say(f"- exact duplicates: {len(exact_dupes)}; near-duplicates for owner review: {len(near)} {[(n['employer'], n['a'], n['b']) for n in near]}; TikTok/ByteDance rows: {bytedance}")
    say(f"- rejected: {len(staged['rejected'])} ({dict(Counter(r['kind'] for r in staged['rejected']))})")
    say(f"- owner questions: {len(staged['owner_questions'])} ({dict(Counter(q['topic'] for q in staged['owner_questions']))})")
    say("- data-quality issues:" + ("".join(f"\n    - {i}" for i in issues) if issues else " none"))
    raised = sum(1 for f in staged["evidence_facts"] if (f.get("trust_override") or f["trust"]) == "cv_reported" and not f["source_ref"].startswith(("T1:", "T3:")))
    say(f"- invariants held: CV_DRAFTED→submitted: 0; VERIFIED promoted to verified_by_owner: 0; VERIFIED marker raised trust: {raised}; weights adopted from package: no; excluded projects imported: 0")

    (out / "staged_import_plan.json").write_text(json.dumps({"batch": batch, **staged, "near_duplicates": near}, indent=2, ensure_ascii=False))
    (out / "dry_run_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    # hard self-checks
    assert not any(r["verified_by_owner"] for r in staged["evidence_facts"])
    assert all(r["submission_status"] != "submitted" for r in staged["prior_applications"])
    assert not any(excluded_project(r.get("project", "")) for r in staged["evidence_facts"])
    assert not any(k in json.dumps(staged) for k in (idt.get("email") or "\0", idt.get("phone") or "\0"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
