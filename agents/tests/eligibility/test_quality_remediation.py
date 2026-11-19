"""Regression tests for the P3-B real-data UAT quality remediation (owner GO 2026-10-30). Synthetic, sanitized fixtures
only: titles mirror the five UAT review cases, descriptions are invented text with the same *shape* (no real JD text)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, evaluate
from internpilot.eligibility.roles import classify_role
from internpilot.eligibility.skills import extract_skill_requirements

from .fixtures import NOW, facts, job_sg_internship, profile_confirmed, profile_unknown

NEW_GRAD_JD = ("We are looking for new graduates to join our engineering team full-time. You will build reliable backend services in Java and Go. "
               "Requirements: a degree in computer science; experience with SQL; prior internship experience is a plus.")
INTERN_JD = ("This 6-month internship sits in our finance team. You will analyse transaction data with SQL and build dashboards. "
             "Requirements: proficiency in Excel; familiarity with Python is preferred. We offer competitive benefits.")


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


# ---- Priority 0: role type ------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("title", "desc", "stored", "kind", "basis"), [
    ("Software Engineer, New Grad", NEW_GRAD_JD, "unknown", "non_internship", "title_non_internship"),          # Stripe-shaped (stored unknown)
    ("Software Engineer, New Grad", NEW_GRAD_JD, "non_internship", "non_internship", "title_non_internship"),   # Palantir-shaped (commitment Full-time)
    ("Software Engineer, New Grad", NEW_GRAD_JD, "internship", "non_internship", "title_non_internship"),       # title beats a contrary classification
    ("Graduate Programme Analyst 2027", "Our two-year graduate programme.", "unknown", "non_internship", "title_non_internship"),
    ("Management Trainee", None, "internship", "non_internship", "title_non_internship"),                      # P2 marks 'trainee' as internship
    ("Software Engineer, Intern", INTERN_JD, "internship", "internship", "stored_internship_with_signal"),
    ("Product Manager Intern", None, "unknown", "internship", "title_internship"),                             # 'Manager' does not override 'Intern'
    ("Full-time Marketing Intern (6 months)", None, "unknown", "internship", "title_internship"),              # SG full-time internships stay internships
    ("Industrial Attachment – Finance", None, "unknown", "internship", "title_internship"),
    ("Financial Data Analyst", INTERN_JD, "unknown", "internship", "description_role_statement"),               # no 'intern' token in title
    ("Data Analyst, Global Growth", "Prior internship experience in analytics is required. You will build dashboards.", "unknown", "ambiguous", "experience_mention_only"),
    ("Fraud Strategist", "You will design fraud rules.", "unknown", "ambiguous", "no_signal"),
    ("Strategic Hunter Account Executive (China)", "You will own strategic accounts.", "unknown", "non_internship", "title_non_internship"),
    ("Data Analyst, Global Growth", "Join us as a data analyst intern for six months.", "unknown", "internship", "description_role_statement"),
    ("Trainee", None, "internship", "ambiguous", "stored_internship_without_signal"),
    ("New Grad or Intern – Software", None, "unknown", "ambiguous", "conflict"),
    ("Software Engineer Internship", None, "non_internship", "ambiguous", "conflict"),
])
def test_role_classifier_cases(title, desc, stored, kind, basis):
    sig = classify_role(title, desc, stored)
    assert (sig.kind, sig.basis) == (kind, basis), sig


def test_new_grad_roles_are_consistent_across_employers_and_never_pass_on_internship_mentions():
    p = profile_confirmed()
    stripe_like = evaluate(job_sg_internship(id="s", employer="Payco", title="Software Engineer, New Grad", internship_type="unknown", description_text=NEW_GRAD_JD), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    palantir_like = evaluate(job_sg_internship(id="p", employer="Dataco", title="Software Engineer, New Grad", internship_type="non_internship", description_text=NEW_GRAD_JD), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    for ev in (stripe_like, palantir_like):
        assert gate(ev, "G5")["result"] == "fail" and ev["eligibility"] == "ineligible"
        assert ev["recommendation"].startswith("not an internship") and "regardless of the fit score" in ev["recommendation"]
    assert gate(stripe_like, "G5")["reason"] == gate(palantir_like, "G5")["reason"]


def test_ambiguous_role_types_stay_unknown_and_recommendation_warns_about_fit():
    ev = evaluate(job_sg_internship(title="Product Strategy & Operations APAC", internship_type="unknown",
                                    description_text="You will work with product teams on strategy. Experience with SQL and stakeholder management required."),
                  profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g5 = gate(ev, "G5")
    assert g5["result"] == "unknown" and ev["eligibility"] == "needs_review"
    assert "a high fit score does not indicate a suitable internship" in ev["recommendation"]
    assert "has no control to change it" in g5["action"] and "classify it on the Jobs page" not in g5["action"]


# ---- Priority 1: skill requirements ---------------------------------------------------------------------------------

def test_skills_are_grounded_curated_and_split_into_required_preferred():
    reqs = {r.skill: r for r in extract_skill_requirements("Financial Data Analyst Intern", INTERN_JD, facts())}
    assert set(reqs) == {"SQL", "Excel / spreadsheets", "Python", "Dashboards / data visualisation"}  # exactly what the text grounds
    assert reqs["Excel / spreadsheets"].level == "required" and reqs["Python"].level == "preferred" and reqs["SQL"].level == "responsibility"
    assert reqs["SQL"].evidenced and reqs["SQL"].best_tier == "owner_attested"
    assert not reqs["Excel / spreadsheets"].evidenced
    # nothing from the benefits sentence, no generic English, no employer names
    assert all(r.excerpt for r in reqs.values())


def test_generic_words_company_names_and_boilerplate_never_appear():
    jd = ("About us: Acme Payments is headquartered in Singapore and millions of businesses use Acme to accept payments. "
          "We offer great benefits and are an equal opportunity employer. You will help across teams with accuracy and abilities.")
    reqs = extract_skill_requirements("Operations Associate", jd, facts())
    assert reqs == []  # 'payments' only in the company description; 'accuracy', 'abilities', 'across' are not skills
    ev = evaluate(job_sg_internship(title="Operations Associate", internship_type="unknown", description_text=jd), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["skill_requirements"]["extracted"] is False and "no reliable skill requirements" in ev["skill_requirements"]["note"]
    assert any(g["kind"] == "missing_input" and g["side"] == "job" and "no reliable skill requirements" in g["missing"] for g in ev["evidence_gaps"])
    assert not any(g["kind"] == "missing_evidence" for g in ev["evidence_gaps"])
    sk = next(d for d in ev["score_breakdown"]["dimensions"] if d["id"] == "skills")
    assert sk["raw"] is None and sk["weighted"] is None
    for bad in ("accuracy", "abilities", "across", "acme", "about"):
        assert bad not in str(ev["warnings"]).lower()


def test_not_evidenced_never_means_lacking():
    ev = evaluate(job_sg_internship(title="Platform Engineering Intern", description_text="Requirements: experience with Kubernetes and Terraform."),
                  profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    gap = next(g for g in ev["evidence_gaps"] if g["kind"] == "missing_evidence")
    assert gap["side"] == "candidate" and "Kubernetes / Docker (required)" in gap["missing"] and "not proof the skill is lacking" in gap["missing"]
    items = ev["skill_requirements"]["items"]
    assert {i["skill"] for i in items} == {"Kubernetes / Docker", "Terraform / infrastructure as code"} and not any(i["evidenced"] for i in items)
    assert "never that the candidate lacks it" in ev["skill_requirements"]["note"]


def test_rejected_fact_never_evidences_a_skill():
    f = facts() + [replace(facts()[0], id="f-rej-sql", claim="SQL expert", review_state="rejected")]
    reqs = {r.skill: r for r in extract_skill_requirements("Analyst Intern", "Requirements: SQL.", f)}
    assert all(fid != "f-rej-sql" for fid, _ in reqs["SQL"].evidenced_by)


# ---- Priority 2: explanation accuracy -------------------------------------------------------------------------------

def test_availability_is_labelled_as_stored_discovery_status():
    ev = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g7 = gate(ev, "G7")
    assert ev["posting_available"] == "listed_open" and "not employer-confirmed availability" in g7["reason"] and g7["tiers"]["status"] == "reported"
    assert "re-verify with the employer" in ev["recommendation"]


def test_gap_sides_and_unknown_hard_statuses_are_preserved():
    ev = evaluate(job_sg_internship(title="Fraud Strategist", internship_type="unknown", description_text="You will design fraud rules."), profile_unknown(), facts(), [], DEFAULT_WEIGHTS, NOW)
    sides = {g.get("gate"): g["side"] for g in ev["evidence_gaps"] if g.get("gate")}
    assert sides["G1"] == sides["G2"] == sides["G4"] == "candidate" and sides["G5"] == "job"
    assert {gate(ev, g)["result"] for g in ("G1", "G2", "G4")} == {"unknown"} and ev["eligibility"] == "needs_review"
