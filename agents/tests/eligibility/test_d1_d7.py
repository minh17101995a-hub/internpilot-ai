"""Regression tests for the final-review defects D1–D7 (P3B_FINAL_EXPLANATION_REVIEW_20261030.md §4), engine 0.4.0,
contract 1.3. Synthetic or sanitised fixtures only; no database, no network, no model."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import jsonschema
import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, ChecklistItem, Fact, evaluate
from internpilot.eligibility.evaluate import CONTRACT_VERSION, LIBRARY_VERSION, evaluation_digest
from internpilot.eligibility.gates import track_phrase_match, track_phrases
from internpilot.eligibility.posting import parse_cohort, parse_window
from internpilot.eligibility.skills import extract_skill_requirements, mention_level, split_pieces

from . import four_job_fixtures as fx
from .fixtures import NOW, facts, job_sg_internship, profile_confirmed, profile_unknown

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())
EXCL = "Pure Software Engineering / Backend Engineering"


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


def ev_for(key: str, profile=None, facts_=None) -> dict:
    e = evaluate(fx.JOBS[key], profile or fx.PROFILE, facts_ if facts_ is not None else fx.FACTS, [], DEFAULT_WEIGHTS, fx.NOW)
    jsonschema.validate(e, SCHEMA)
    return e


def test_versions_bumped_for_changed_semantics():
    assert CONTRACT_VERSION == "1.3" and LIBRARY_VERSION == "p3b-0.5.0"  # 0.5.0: P3-C provenance/metadata (contract shape unchanged)
    assert SCHEMA["properties"]["contract_version"]["const"] == "1.3"


# ---- D1: graduation cohort ----------------------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "expr", "inside_2027_07"), [
    ("You must be planning to graduate in late 2027 or 2028, and this should be your final internship.", "late 2027 or 2028", False),
    ("Open to students graduating in 2027.", "2027", True),
    ("This programme is for the class of 2028.", "2028", False),
    ("Candidates with an expected graduation between December 2026 and August 2027.", "December 2026 and August 2027", True),
    ("Students graduating by 2027 are welcome.", "2027", True),
])
def test_cohort_phrasings_are_parsed(text, expr, inside_2027_07):
    from internpilot.eligibility.posting import cohort_contains
    c = parse_cohort(text)
    assert c.status == "stated" and c.expression == expr
    assert cohort_contains(c, (2027, 7)) is inside_2027_07


def test_cohort_is_never_an_internship_date():
    text = "You must be planning to graduate in late 2027 or 2028, and this should be your final internship."
    assert parse_window(text).status == "not_specified"  # was 'vague' before: the cohort sentence fed the window
    assert parse_window("The internship runs in Summer 2027.").status == "vague"  # genuine vague window unchanged
    assert parse_cohort("Applications close in late 2026; interviews in early 2027.").status == "not_specified"


def test_palantir_cohort_is_reported_in_g9_as_unknown_with_a_specific_action():
    e = ev_for("5f6f071b")
    g9, g3 = gate(e, "G9"), gate(e, "G3")
    assert g9["result"] == "unknown" and g9["assessment"] == "unknown"  # never the old false confirmed_pass
    assert "enrolment_or_year_of_study" in g9["inputs"]["families_found"]
    assert g9["inputs"]["graduation cohort (posting)"].startswith("'late 2027 or 2028' → 2027-09..2027-12, 2028-01..2028-12")
    assert "anticipated — not university-confirmed" in g9["inputs"]["expected graduation (E8)"]
    assert "OUTSIDE" in g9["inputs"]["comparison"] and "final internship" in g9["inputs"]["cohort conditions (posting)"]
    assert "Ask the employer whether a 2027-07 graduation qualifies for 'late 2027 or 2028'" in g9["action"]
    assert "check it with university" in g9["action"] and "nothing is inferred" in g9["action"]
    assert "planning to graduate in late 2027 or 2028" in g9["posting_excerpt"]
    # G3 stays about the internship end date; it does not fabricate one from the cohort
    assert g3["inputs"]["posting end (month)"] == "not_specified" and g3["assessment"] == "not_specified"
    assert "is not used as an end date" in g3["reason"] and "assessed in G9" in g3["inputs"]["posting graduation-cohort condition"]
    assert gate(e, "G4")["inputs"]["posting window"] == "not_specified"
    assert e["eligibility"] == "needs_review"


def test_cohort_inside_still_unknown_and_documented_graduation_still_never_passes():
    job = job_sg_internship(description_text="Open to students graduating in 2027. You will build funnel dashboards with SQL.")
    doc_e8 = ChecklistItem("owner_confirmed", "document", "2026-10-28", "Graduation July 2027 per registrar letter", has_document=True)
    p = replace(profile_confirmed(), checklist={**profile_confirmed().checklist, "E8": doc_e8})
    e = evaluate(job, p, facts(), [], DEFAULT_WEIGHTS, NOW)
    g9 = gate(e, "G9")
    assert g9["result"] == "unknown" and "appears inside it" in g9["inputs"]["comparison"]
    # P3-C: a document without university_confirmed provenance AND a reference stays anticipated
    assert "documented" in g9["inputs"]["expected graduation (E8)"] and "anticipated" in g9["inputs"]["expected graduation (E8)"]
    assert e["eligibility"] == "needs_review"  # a stated cohort keeps G9 unknown even on fully confirmed evidence


def test_cohort_without_e8_graduation_cannot_be_compared():
    job = job_sg_internship(description_text="Class of 2028 only. You will build funnel dashboards with SQL.")
    e = evaluate(job, profile_unknown(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g9 = gate(e, "G9")
    assert g9["result"] == "unknown" and g9["inputs"]["expected graduation (E8)"] == "not recorded"
    assert "Record your expected graduation month on E8" in g9["action"]


# ---- D2: owner track exclusions (Option A) -----------------------------------------------------------------------

@pytest.mark.parametrize(("title", "phrase"), [
    ("Software Engineer Intern", "software engineering"),
    ("Backend Engineering Intern", "backend engineering"),
    ("Back-end Engineer Intern", "backend engineering"),
    ("AI Solutions Engineer Intern", None),
    ("Integration Reliability Engineer Intern, Technical Operations", None),
    ("Financial Data Analyst Intern", None),
])
def test_compound_label_phrases_match_titles(title, phrase):
    assert track_phrase_match(EXCL, title) == phrase


def test_phrases_are_meaningful_not_single_broad_words():
    assert [p for _, p in track_phrases(EXCL)] == ["software engineering", "backend engineering"]
    assert track_phrases("Engineering / Data / Product") == []  # broad single words never become phrases
    assert track_phrase_match("Engineering / Data", "AI Solutions Engineer Intern") is None


def _with_exclusions(tracks=(), companies=()):
    p = profile_unknown()
    return replace(p, excluded_tracks=tuple(tracks), excluded_companies=tuple(companies))


def test_possible_match_needs_owner_confirmation_and_is_never_applied():
    p = _with_exclusions([EXCL])
    e = evaluate(job_sg_internship(title="Software Engineer Intern"), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    jsonschema.validate(e, SCHEMA)
    g8 = gate(e, "G8")
    assert g8["result"] == "unknown" and "owner confirmation required" in g8["reason"] and "not excluded automatically" in g8["reason"]
    assert e["owner_excluded"] is False and e["owner_exclusion"]["status"] == "possible_match"
    assert "software engineering" in e["owner_exclusion"]["matched"]
    assert e["recommendation"].startswith("confirm the possible owner-exclusion match first")
    assert any(g.get("gate") == "G8" and g["side"] == "candidate" for g in e["evidence_gaps"])
    assert p.excluded_tracks == (EXCL,) and e["profile_version"] == p.profile_version  # stored preferences untouched


def test_exact_labels_still_exclude_and_word_boundaries_hold():
    e = evaluate(job_sg_internship(title="Backend Engineering Intern"), _with_exclusions(["Backend Engineering"]), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert e["owner_excluded"] is True and e["owner_exclusion"]["status"] == "excluded" and "(exact label)" in gate(e, "G8")["reason"]
    sales = _with_exclusions(["Sales"])
    assert evaluate(job_sg_internship(title="Sales Intern"), sales, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_exclusion"]["status"] == "excluded"
    assert evaluate(job_sg_internship(title="Salesforce Administrator Intern"), sales, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_exclusion"]["status"] == "none"


def test_employer_exclusion_is_separate_and_exact():
    meta = _with_exclusions(companies=["Meta"])
    assert evaluate(job_sg_internship(employer="Metabase Pte Ltd"), meta, facts(), [], DEFAULT_WEIGHTS, NOW)["owner_exclusion"]["status"] == "none"
    e = evaluate(job_sg_internship(employer="Meta"), meta, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert e["owner_exclusion"]["status"] == "excluded" and "excluded company" in gate(e, "G8")["reason"]
    assert e["eligibility"] == "needs_review"  # an exclusion is a preference, never legal or academic ineligibility


# ---- D3 / D4 / D5: skill requirements ------------------------------------------------------------------------------

def test_experience_coding_in_is_a_requirement_with_example_languages():
    reqs = {r.skill: r.level for r in extract_skill_requirements("Software Engineer, Internship", fx.PALANTIR_JD, [])}
    assert reqs == {"Python": "example", "Java": "example", "JavaScript / TypeScript": "example", "C / C++": "example"}
    direct = {r.skill: r.level for r in extract_skill_requirements("Intern", "Experience programming with Python is required.", [])}
    assert direct == {"Python": "required"}


@pytest.mark.parametrize(("piece", "needle", "expected"), [
    ("In this role you will work with real financial data, gain experience in payments data analysis.", "data analysis", None),
    ("We work mostly in Ruby, Java, Javascript, Go, and Scala.", "Java", None),
    ("The APAC Payments TechOps team ensures the accuracy of financial data and needs analysts.", "Payments", None),
    ("Open-source technologies like Cassandra, Spark, Elasticsearch, React, and Redux", "Spark", None),
    ("Example projects include creating dashboards to surface aging balance trends.", "dashboards", None),
    ("Experience with tools such as Tableau or Looker is a plus.", "Tableau", "preferred"),
    ("Familiarity with SQL and data tooling (e.g. Python) and data visualization.", "data visualization", "required"),
    ("Familiarity with SQL and data tooling (e.g. Python) and data visualization.", "Python", "example"),
    ("Analyze data by writing SQL queries.", "SQL", "responsibility"),
])
def test_requirement_versus_context(piece, needle, expected):
    assert mention_level(piece, piece.index(needle))[0] == expected


def test_abbreviations_do_not_split_statements_and_git_is_extracted():
    pieces = split_pieces("Familiarity with developer tools (e.g. git) and data visualization. You will build dashboards.")
    assert pieces[0] == "Familiarity with developer tools (e.g. git) and data visualization."
    reqs = {r.skill: r.level for r in extract_skill_requirements("Intern", "- Familiarity with the command line and version control (e.g. git)\n", [])}
    assert reqs == {"Git": "required"}
    fda = {r.skill: r.level for r in extract_skill_requirements("Financial Data Analyst Intern", fx.FDA_JD, [])}
    assert fda["Git"] == "example" and fda["Dashboards / data visualisation"] == "required"
    assert fda["Payments / fintech"] == "responsibility"  # no longer 'required' from the team description


# ---- D6: experience score ------------------------------------------------------------------------------------------

def test_generic_word_overlap_earns_no_experience_credit():
    for key in fx.JOBS:
        e = ev_for(key)
        exp = next(d for d in e["score_breakdown"]["dimensions"] if d["id"] == "experience")
        assert exp["raw"] == 0.0 and exp["facts"] == [] and exp["reason"].startswith("insufficient evidence")
        assert any(w.startswith("experience: insufficient grounded evidence") for w in e["warnings"])


def test_grounded_experience_is_credited_with_terms_not_claim_text():
    extra = Fact("f-exp-sql", "experience", "Built SQL reconciliation reports for payments operations", "document_backed", True, "accepted", "cv_match")
    e = ev_for("93f77d25", facts_=[*fx.FACTS, extra])
    exp = next(d for d in e["score_breakdown"]["dimensions"] if d["id"] == "experience")
    assert [f["fact_id"] for f in exp["facts"]] == ["f-exp-sql"]
    assert list(exp["facts"][0]["matched"]) == ["Accounting / financial analysis", "Payments / fintech", "SQL"] and 0 < exp["raw"] < 1


def test_no_grounded_job_terms_means_experience_not_computed():
    e = evaluate(job_sg_internship(title="Operations Associate", internship_type="unknown", description_text="About us: we are a great company with many people."),
                 profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    exp = next(d for d in e["score_breakdown"]["dimensions"] if d["id"] == "experience")
    assert exp["raw"] is None and "generic words are never used" in exp["reason"]


# ---- D7: privacy at source + determinism ---------------------------------------------------------------------------

def test_outputs_carry_no_claim_text_notes_or_imported_text():
    p = replace(fx.PROFILE, reported_context={"work_auth": "IMPORTED-PRIVATE-TEXT student pass"})
    for key in fx.JOBS:
        text = json.dumps(ev_for(key, profile=p))
        for f in fx.FACTS:
            assert f.claim not in text and f.claim[:30] not in text
        for secret in ("SYNTHETIC-UNVERIFIED-CLAIM", "subject to university confirmation", "IMPORTED-PRIVATE-TEXT", "http"):
            assert secret not in text
        assert "present (not shown)" in text
    gap = next(g for g in ev_for("5f6f071b")["evidence_gaps"] if g["kind"] == "excluded_evidence")
    assert gap == {"fact_id": "f-unver", "side": "candidate", "kind": "excluded_evidence", "category": "skill",
                   "missing": "fact f-unver… (skill, left_unverified) not usable as evidence", "action": "Re-review the fact with a document if it should count"}


def test_digest_is_deterministic_and_reflects_new_fields():
    a, b = ev_for("5f6f071b"), ev_for("5f6f071b")
    assert a == b and a["evaluation_sha256"] == evaluation_digest(a)
    p = replace(fx.PROFILE, excluded_tracks=())
    c = ev_for("5f6f071b", profile=p)
    assert c["owner_exclusion"]["status"] == "none" and c["evaluation_sha256"] != a["evaluation_sha256"]


def test_every_open_gate_explains_itself():
    for key in fx.JOBS:
        e = ev_for(key)
        for g in e["eligibility_reasons"]:
            if g["result"] != "pass":
                assert g["action"] and g["reason"]
        for item in e["skill_requirements"]["items"]:
            assert item["excerpt"] and len(item["excerpt"]) <= 120 and item["level"] in ("required", "example", "preferred", "responsibility", "title")
