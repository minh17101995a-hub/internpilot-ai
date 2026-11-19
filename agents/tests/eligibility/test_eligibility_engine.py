"""P3-B eligibility engine — local, synthetic fixtures only. Owner requirements (2026-10-28): unknown-state
preservation, strict G1/G2 evidence, trust-tier downgrades, owner exclusions ≠ legal ineligibility, missing JD cap,
stale/closed postings, determinism, rejected facts, schema validation, no submission inference."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import jsonschema
import pytest

from internpilot.eligibility import DEFAULT_WEIGHTS, Weights, evaluate
from internpilot.eligibility.evaluate import to_json
from internpilot.eligibility.tiers import fact_tier
from internpilot.eligibility.types import ChecklistItem, Fact

from .fixtures import (
    ITEM_ATT,
    ITEM_DOC,
    NOW,
    facts,
    history_cv_drafted,
    job_sg_internship,
    profile_attested_only,
    profile_confirmed,
    profile_unknown,
)

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "src" / "internpilot" / "schemas" / "job_evaluation.schema.json").read_text())


def gate(ev: dict, gid: str) -> dict:
    return next(g for g in ev["eligibility_reasons"] if g["gate"] == gid)


def test_every_output_validates_against_the_contract_and_is_deterministic():
    for p in (profile_unknown(), profile_attested_only(), profile_confirmed()):
        for j in (job_sg_internship(), job_sg_internship(description_text=None), job_sg_internship(status="closed")):
            a = evaluate(j, p, facts(), history_cv_drafted(), DEFAULT_WEIGHTS, NOW)
            b = evaluate(j, p, facts(), history_cv_drafted(), DEFAULT_WEIGHTS, NOW)
            jsonschema.validate(a, SCHEMA)
            assert to_json(a) == to_json(b) and a["evaluation_sha256"] == b["evaluation_sha256"]
            assert a["model_version"] is None and a["safeguards"] == {"writes": "none", "model_calls": "none", "hosted": False}
            assert a["job_id"] == j.id and a["profile_id"] == p.profile_id and a["profile_version"] == p.profile_version


def test_unknown_profile_never_becomes_eligible_and_explains_every_gap():
    ev = evaluate(job_sg_internship(), profile_unknown(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["eligibility"] == "needs_review"
    assert {gate(ev, g)["result"] for g in ("G1", "G2", "G3", "G4")} == {"unknown"}
    assert gate(ev, "G5")["result"] == "pass" and gate(ev, "G6")["result"] == "pass"
    for g in ("G1", "G2", "G3", "G4"):
        assert gate(ev, g)["action"], g
    kinds = {x["kind"] for x in ev["evidence_gaps"]}
    assert "unknown" in kinds and "reported_context" in kinds
    # imported context is shown as reported and never used to pass a gate
    assert "imported work_auth (reported, not used)" in gate(ev, "G1")["inputs"]
    assert "not confirmed" in gate(ev, "G1")["reason"]


def test_owner_attestation_alone_does_not_establish_work_or_school_eligibility():
    ev = evaluate(job_sg_internship(), profile_attested_only(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert gate(ev, "G1")["result"] == "unknown" and "attestation alone" in gate(ev, "G1")["reason"]
    assert gate(ev, "G2")["result"] == "unknown" and "attestation alone" in gate(ev, "G2")["reason"]
    assert gate(ev, "G1")["tiers"]["E1"] == "owner_attested" and gate(ev, "G1")["tiers"]["work_auth_status"] == "confirmed"
    assert gate(ev, "G3")["result"] == "pass" and "anticipated" in gate(ev, "G3")["reason"]  # the owner's own enrolment may be attested
    assert ev["eligibility"] == "needs_review"


def test_fully_confirmed_profile_is_eligible_and_recommendation_is_informational():
    ev = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["eligibility"] == "eligible" and ev["posting_available"] == "listed_open" and ev["owner_excluded"] is False
    assert all(gate(ev, g)["result"] == "pass" for g in ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"))
    assert ev["score"] is not None and 0 < ev["score"] <= 100 and ev["score_title_only"] is False
    assert ev["evidence_confidence"] in ("high", "medium") and {"f-skill-conf", "f-exp-conf"} & set(ev["evidence_fact_ids"])
    assert "informational" in ev["recommendation"] and "eligible on the checks performed" in ev["recommendation"]


def test_downgrading_a_confirmed_status_only_moves_away_from_eligible():
    base = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)["eligibility"]
    assert base == "eligible"
    p = profile_confirmed()
    for mutated in (
        replace(p, work_auth_status="unknown"),
        replace(p, school_eligibility_status="needs_review"),
        replace(p, checklist={**p.checklist, "E1": ITEM_ATT}),
        replace(p, checklist={**p.checklist, "E3": ChecklistItem("owner_confirmed", "none", "2026-10-28")}),
        replace(p, availability_start=None),
    ):
        ev = evaluate(job_sg_internship(), mutated, facts(), [], DEFAULT_WEIGHTS, NOW)
        assert ev["eligibility"] == "needs_review", mutated
    # a genuine failure: posting longer than the confirmed allowed duration
    ev = evaluate(job_sg_internship(posting_duration_months=12), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["eligibility"] == "ineligible" and gate(ev, "G2")["result"] == "fail" and "actual eligibility failure" in ev["eligibility_basis"]


def test_posting_citizenship_phrase_turns_a_pass_into_unknown_never_pass_by_inference():
    j = job_sg_internship(description_text="Growth experiments and funnel analytics. Singaporeans only; no work pass sponsorship.")
    ev = evaluate(j, profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    g1 = gate(ev, "G1")
    assert g1["result"] == "unknown" and g1["posting_excerpt"] and "Singaporeans only" in g1["posting_excerpt"]
    assert ev["eligibility"] == "needs_review"


def test_owner_exclusion_is_reported_separately_and_never_as_legal_ineligibility():
    ev = evaluate(job_sg_internship(employer="Blocked Co Pte Ltd"), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev["eligibility"] == "eligible" and ev["owner_excluded"] is True
    assert gate(ev, "G8")["result"] == "fail" and gate(ev, "G8")["category"] == "owner_exclusion"
    assert ev["recommendation"].startswith("skip by owner preference")
    ev2 = evaluate(job_sg_internship(title="Sales Development Intern"), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert ev2["owner_excluded"] is True and ev2["eligibility"] in ("eligible", "needs_review")


def test_missing_job_description_caps_the_score_and_labels_title_only():
    w = Weights(tier_reported=1.0, tier_owner_attested=1.0)  # make a high raw fit easy to reach
    full = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], w, NOW)
    ev = evaluate(job_sg_internship(description_text=None), profile_confirmed(), facts(), [], w, NOW)
    assert ev["score_title_only"] is True and ev["score"] is not None and ev["score"] <= 60
    assert any("title-only" in x for x in ev["warnings"]) and any(g["kind"] == "missing_input" for g in ev["evidence_gaps"])
    assert ev["evidence_confidence"] in ("low", "none")
    assert full["score_title_only"] is False
    # cap applied when the title-only raw score would exceed it
    hi = evaluate(job_sg_internship(description_text=None, title="Growth Strategy Product Analytics Growth Experiments Funnel Analytics Intern"), profile_confirmed(), facts(), [], Weights(tier_reported=1.0, tier_owner_attested=1.0, title_only_cap=10.0), NOW)
    assert hi["score"] == 10.0 and hi["score_capped"] is True


def test_stale_closed_and_unverified_postings():
    assert evaluate(job_sg_internship(status="closed"), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)["posting_available"] == "closed"
    assert evaluate(job_sg_internship(status="stale"), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)["posting_available"] == "closed"
    old = evaluate(job_sg_internship(last_seen_at=NOW - timedelta(days=45)), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert old["posting_available"] == "unknown" and "beyond the 30-day window" in gate(old, "G7")["reason"]
    unv = evaluate(job_sg_internship(status="unverified"), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert unv["posting_available"] == "unknown"  # freshness alone never proves liveness
    assert unv["eligibility"] == "eligible"  # availability is reported separately from eligibility


def test_rejected_and_left_unverified_facts_count_zero_and_are_listed():
    ev = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert "f-skill-rej" not in ev["evidence_fact_ids"]
    skills = next(d for d in ev["score_breakdown"]["dimensions"] if d["id"] == "skills")
    assert all(f["fact_id"] != "f-skill-rej" for f in skills["facts"])
    assert any(g["kind"] == "excluded_evidence" and g["fact_id"] == "f-skill-rej" for g in ev["evidence_gaps"])
    assert any("excluded as rejected" in w for w in ev["warnings"])
    assert fact_tier(Fact("x", "skill", "a", "document_backed", True, "left_unverified", "cv_match")) == "unknown"


def test_trust_tiers_and_quantified_achievements():
    assert fact_tier(Fact("a", "skill", "c", "document_backed", True, "accepted", "cv_match")) == "confirmed"
    assert fact_tier(Fact("b", "skill", "c", "document_backed", True, "accepted", "none")) == "owner_attested"
    assert fact_tier(Fact("c", "skill", "c", "owner_attested", True, "accepted", "none")) == "owner_attested"
    assert fact_tier(Fact("d", "skill", "c", "self_reported", False, "pending", "none")) == "reported"
    assert fact_tier(Fact("e", "skill", "c", "cv_reported", False, "pending", "none")) == "reported"
    assert fact_tier(Fact("f", "achievement", "c", "document_backed", True, "accepted", "cv_match", quantified=True)) == "owner_attested"
    assert fact_tier(Fact("g", "achievement", "c", "document_backed", True, "accepted", "independent", quantified=True)) == "confirmed"
    # D6: an achievement counts toward experience only when it mentions the job's grounded skills/role
    quant = Fact("f-ach-quant2", "achievement", "Acme: funnel analytics dashboards used by 1000+ users (2024)", "document_backed", True, "accepted", "cv_match", quantified=True)
    ev = evaluate(job_sg_internship(), profile_confirmed(), [*facts(), quant], [], DEFAULT_WEIGHTS, NOW)
    exp = next(d for d in ev["score_breakdown"]["dimensions"] if d["id"] == "experience")
    tiers = {f["fact_id"]: f["tier"] for f in exp["facts"]}
    assert tiers.get("f-ach-quant2") == "owner_attested" and tiers.get("f-exp-conf") == "confirmed"
    assert "f-ach-quant" not in tiers  # 'Users 1000+ growth' shares only a generic word with the job


def test_tier_downgrade_lowers_the_score_monotonically():
    f = facts()
    hi = evaluate(job_sg_internship(), profile_confirmed(), f, [], DEFAULT_WEIGHTS, NOW)["score"]
    downgraded = [replace(x, trust="self_reported", verified_by_owner=False, corroboration="none") if x.id in ("f-skill-conf", "f-exp-conf") else x for x in f]
    lo = evaluate(job_sg_internship(), profile_confirmed(), downgraded, [], DEFAULT_WEIGHTS, NOW)["score"]
    assert hi is not None and lo is not None and lo < hi


def test_cv_drafts_and_history_never_affect_eligibility_or_score():
    a = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    b = evaluate(job_sg_internship(), profile_confirmed(), facts(), history_cv_drafted(), DEFAULT_WEIGHTS, NOW)
    assert (a["eligibility"], a["score"], a["owner_excluded"]) == (b["eligibility"], b["score"], b["owner_excluded"])
    assert b["prior_history_flags"][0]["research_stage"] == "cv_drafted" and b["prior_history_flags"][0]["submission_state"] == "unknown"
    assert "not a submission" in b["prior_history_flags"][0]["note"]
    assert "submitted" not in b["recommendation"]


def test_reported_only_inputs_can_never_yield_eligible():
    """Property: with every E-item at most owner-attested and hard statuses anything, eligibility is never 'eligible'."""
    for wa in ("unknown", "needs_review", "owner_confirmed"):
        for se in ("unknown", "needs_review", "owner_confirmed"):
            p = replace(profile_attested_only(), work_auth_status=wa, school_eligibility_status=se)
            assert evaluate(job_sg_internship(), p, facts(), [], DEFAULT_WEIGHTS, NOW)["eligibility"] != "eligible"


def test_weights_must_sum_to_one_and_now_is_required():
    with pytest.raises(ValueError):
        Weights(skills=0.5).validate()
    with pytest.raises(ValueError):
        evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, None)
    assert DEFAULT_WEIGHTS.skills == 0.35 and DEFAULT_WEIGHTS.track == 0.25 and DEFAULT_WEIGHTS.experience == 0.20 and DEFAULT_WEIGHTS.preferences == 0.15 and DEFAULT_WEIGHTS.completeness == 0.05
    assert DEFAULT_WEIGHTS.title_only_cap == 60 and DEFAULT_WEIGHTS.freshness_days == 30
    assert ITEM_DOC.evidence_type == "document"


# ---- targeted review (2026-10-28): job-specific requirements, absence of evidence, digest ------------------------------

def test_general_evidence_never_satisfies_a_posting_specific_requirement():
    """G9: a confirmed profile (G1–G4 pass) still gets needs_review when the posting states a job-specific restriction
    in any detected family; a missing description leaves the requirements unreadable (unknown)."""
    p = profile_confirmed()
    base = evaluate(job_sg_internship(), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert base["eligibility"] == "eligible" and gate(base, "G9")["result"] == "pass"
    phrases = {
        "enrolment_or_year_of_study": "Open to penultimate year students of a local university.",
        "duration_or_commitment": "Minimum 6 months full-time commitment required.",
        "language_or_clearance": "Fluent in Mandarin required for this role.",
        "citizenship_or_residency": "Singapore Citizens and Permanent Residents only.",
        "age_or_other_statutory": "Applicants must have completed National Service.",
    }
    for family, text in phrases.items():
        ev = evaluate(job_sg_internship(description_text="Growth experiments and funnel analytics. " + text), p, facts(), [], DEFAULT_WEIGHTS, NOW)
        g9 = gate(ev, "G9")
        assert g9["result"] == "unknown" and family in g9["reason"] and g9["tiers"].get(family) == "unknown", family
        assert ev["eligibility"] == "needs_review" and g9["action"]
        assert all(gate(ev, g)["result"] == "pass" for g in ("G2", "G3", "G4")), "general gates still pass; they just do not satisfy the posting-specific restriction"
    nojd = evaluate(job_sg_internship(description_text=None), p, facts(), [], DEFAULT_WEIGHTS, NOW)
    assert gate(nojd, "G9")["result"] == "unknown" and "unreadable" in gate(nojd, "G9")["reason"] and nojd["eligibility"] == "needs_review"
    # G9 never fails on its own: a contradiction needs the owner
    assert all(gate(evaluate(job_sg_internship(description_text=t), p, facts(), [], DEFAULT_WEIGHTS, NOW), "G9")["result"] != "fail" for t in phrases.values())


def test_absence_of_skill_evidence_is_explained_as_missing_not_lacking():
    j = job_sg_internship(title="Platform Engineering Intern", description_text="We need Kubernetes orchestration and Terraform infrastructure automation experience.")
    ev = evaluate(j, profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    skills = next(d for d in ev["score_breakdown"]["dimensions"] if d["id"] == "skills")
    assert skills["raw"] == 0.0 and skills["facts"] == []
    w = next(x for x in ev["warnings"] if x.startswith("absence of evidence is not evidence of absence"))
    assert "kubernetes" in w.lower() and "terraform" in w.lower() and "not the candidate's actual abilities" in w
    gap = next(g for g in ev["evidence_gaps"] if g["kind"] == "missing_evidence")
    assert "not proof the skill is lacking" in gap["missing"] and "nothing is inferred either way" in gap["action"]
    assert ev["evidence_confidence"] == "none"


def test_digest_is_canonical_and_not_self_inclusive():
    import hashlib

    from internpilot.eligibility.evaluate import evaluation_digest
    ev = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    body = {k: v for k, v in ev.items() if k != "evaluation_sha256"}
    expected = hashlib.sha256(json.dumps(body, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()
    assert ev["evaluation_sha256"] == expected == evaluation_digest(ev)
    # recomputing over the full object (digest included) must NOT reproduce it — proof the hash excludes itself
    assert hashlib.sha256(json.dumps(ev, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest() != ev["evaluation_sha256"]
    # pinned time, same version, same rules → identical; a different pinned time → different evaluated_at and digest
    again = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert to_json(again) == to_json(ev)
    later = evaluate(job_sg_internship(), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW + timedelta(seconds=1))
    assert later["evaluation_sha256"] != ev["evaluation_sha256"] and later["eligibility"] == ev["eligibility"]
    # a different profile version with identical content is a different evaluation (version is part of the identity)
    v2 = evaluate(job_sg_internship(), replace(profile_confirmed(), profile_version=99), facts(), [], DEFAULT_WEIGHTS, NOW)
    assert v2["evaluation_sha256"] != ev["evaluation_sha256"]


def test_tokeniser_strips_punctuation_and_requirement_words_from_missing_evidence_lists():
    from internpilot.eligibility.scoring import tokens
    assert tokens("Singaporeans only. Build dashboards with SQL.") == {"dashboards", "sql"}  # requirement nouns and generic verbs are not skill evidence
    assert "sql." not in tokens("with SQL.") and "only" not in tokens("Singaporeans only")
    ev = evaluate(job_sg_internship(description_text="Singaporeans only. Growth experiments."), profile_confirmed(), facts(), [], DEFAULT_WEIGHTS, NOW)
    gap = next((g for g in ev["evidence_gaps"] if g["kind"] == "missing_evidence"), None)
    assert gap is None or ("only" not in gap["missing"] and "experiments." not in gap["missing"])
